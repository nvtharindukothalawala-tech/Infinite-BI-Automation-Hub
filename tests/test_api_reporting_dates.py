"""Reporting date API regression tests."""

import secrets
import sqlite3
import hashlib

from contextlib import contextmanager

import pytest

from fastapi.testclient import TestClient

from backend.app.main import app

from backend.app.dependencies.database import (
    read_only_database,
)

from backend.app.services import reporting_dates


@pytest.fixture
def reporting_database(tmp_path):

    path = tmp_path / "reporting_dates.db"

    connection = sqlite3.connect(path)

    try:

        connection.executescript("""
            CREATE TABLE pipeline_runs (
                run_id INTEGER PRIMARY KEY
            );

            CREATE TABLE fact_sales (
                run_id INTEGER,
                date_id TEXT
            );

            CREATE TABLE fact_returns (
                run_id INTEGER,
                date_id TEXT
            );
        """)

        connection.executemany(
            "INSERT INTO pipeline_runs VALUES (?)",
            [(1,), (2,), (3,)],
        )

        connection.executemany(
            "INSERT INTO fact_sales VALUES (?, ?)",
            [
                (1, "2026-01-01"),
                (1, "2026-01-02"),
                (1, "2026-01-02"),

                (2, "2026-01-01"),
                (2, "2026-01-02"),
                (2, "2026-01-02"),
                (2, "2026-01-03"),
                (2, "2026-01-05"),
            ],
        )

        connection.executemany(
            "INSERT INTO fact_returns VALUES (?, ?)",
            [
                (1, "2026-01-01"),
                (2, "2026-01-01"),
                (2, "2026-01-02"),
                (2, "2026-01-06"),
            ],
        )

        connection.commit()

    finally:

        connection.close()

    return path


@pytest.fixture
def client(monkeypatch, reporting_database):

    token = secrets.token_urlsafe(48)

    monkeypatch.setenv(
        "INFINITE_REPORT_API_TOKEN",
        token,
    )

    @contextmanager
    def isolated_connection():

        with read_only_database(
            reporting_database
        ) as connection:

            yield connection

    monkeypatch.setattr(
        reporting_dates,
        "read_only_database",
        isolated_connection,
    )

    with TestClient(
        app,
        base_url="http://127.0.0.1",
        headers={"X-API-Key": token},
    ) as test_client:

        yield test_client


def get_dates(client, run_id=2):

    response = client.get(
        f"/api/snapshots/{run_id}/dates"
    )

    assert response.status_code == 200

    return response.json()


def test_reporting_date_count(client):

    data = get_dates(client)

    assert data["total"] == 5

    assert len(data["dates"]) == 5


def test_reporting_date_range(client):

    data = get_dates(client)

    assert data["first_date"] == "2026-01-01"
    assert data["latest_date"] == "2026-01-06"


def test_date_ordering(client):

    data = get_dates(client)

    dates = [
        item["report_date"]
        for item in data["dates"]
    ]

    assert dates == sorted(
        set(dates),
        reverse=True,
    )


def test_snapshot_isolation(client):

    first = get_dates(client, 1)
    second = get_dates(client, 2)

    assert first["total"] == 2
    assert second["total"] == 5

    assert first["latest_date"] == "2026-01-02"
    assert second["latest_date"] == "2026-01-06"


def test_sales_record_count(client):

    data = get_dates(client)

    record = next(
        item for item in data["dates"]
        if item["report_date"] == "2026-01-02"
    )

    assert record["sales_rows"] == 2
    assert record["returns_rows"] == 1


def test_missing_return_records(client):

    data = get_dates(client)

    record = next(
        item for item in data["dates"]
        if item["report_date"] == "2026-01-03"
    )

    assert record["returns_rows"] == 0
    assert record["has_return_records"] is False
    assert record["has_sales_records"] is True


def test_return_only_date(client):

    data = get_dates(client)

    record = next(
        item for item in data["dates"]
        if item["report_date"] == "2026-01-06"
    )

    assert record["sales_rows"] == 0
    assert record["has_sales_records"] is False
    assert record["has_return_records"] is True


def test_first_date_comparison_unavailable(client):

    data = get_dates(client)

    first = data["dates"][-1]

    assert first["previous_day_has_records"] is False


def test_missing_previous_day(client):

    data = get_dates(client)

    record = next(
        item for item in data["dates"]
        if item["report_date"] == "2026-01-05"
    )

    assert record["previous_day_has_records"] is False


def test_available_previous_day(client):

    data = get_dates(client)

    record = next(
        item for item in data["dates"]
        if item["report_date"] == "2026-01-03"
    )

    assert record["previous_day_has_records"] is True


def test_unknown_snapshot(client):

    response = client.get(
        "/api/snapshots/999/dates"
    )

    assert response.status_code == 404


@pytest.mark.parametrize(
    "run_id",
    ["0", "-1", "invalid"],
)
def test_invalid_snapshot(client, run_id):

    response = client.get(
        f"/api/snapshots/{run_id}/dates"
    )

    assert response.status_code == 422


def test_empty_snapshot(client):

    data = get_dates(client, 3)

    assert data["total"] == 0
    assert data["dates"] == []
    assert data["first_date"] is None
    assert data["latest_date"] is None


def test_source_completeness(client):

    data = get_dates(client)

    assert data["source_completeness_verified"] is False

    assert all(
        item["source_completeness_verified"] is False
        for item in data["dates"]
    )


def test_cache_policy(client):

    response = client.get(
        "/api/snapshots/2/dates"
    )

    assert response.status_code == 200

    assert response.headers["Cache-Control"] == "no-store"


def test_database_preservation(
    client,
    reporting_database,
):

    before = hashlib.sha256(
        reporting_database.read_bytes()
    ).hexdigest()

    for run_id in (1, 2, 3):

        get_dates(client, run_id)

    after = hashlib.sha256(
        reporting_database.read_bytes()
    ).hexdigest()

    assert before == after


def test_database_unavailable(client, monkeypatch):

    @contextmanager
    def unavailable():

        raise FileNotFoundError(
            "Fictional database unavailable."
        )

        yield

    monkeypatch.setattr(
        reporting_dates,
        "read_only_database",
        unavailable,
    )

    response = client.get(
        "/api/snapshots/2/dates"
    )

    assert response.status_code == 503
