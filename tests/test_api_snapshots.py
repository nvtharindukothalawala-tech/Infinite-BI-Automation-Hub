"""Snapshot API tests with an isolated SQLite database."""

import sqlite3
import secrets
import hashlib

from contextlib import contextmanager

import pytest

from fastapi.testclient import TestClient

from backend.app.main import app

from backend.app.dependencies.database import (
    read_only_database,
)

from backend.app.services import snapshots


@pytest.fixture
def snapshot_database(tmp_path):

    path = tmp_path / "test_analytics.db"

    connection = sqlite3.connect(path)

    try:

        connection.execute("""
            CREATE TABLE pipeline_runs (
                run_id INTEGER PRIMARY KEY,
                loaded_at_utc TEXT NOT NULL,
                sales_row_count INTEGER NOT NULL,
                returns_row_count INTEGER NOT NULL
            )
        """)

        connection.executemany(
            """
            INSERT INTO pipeline_runs
            VALUES (?, ?, ?, ?)
            """,
            [
                (
                    1,
                    "2026-01-01T06:00:00+00:00",
                    100,
                    5,
                ),
                (
                    2,
                    "2026-01-01T07:00:00+00:00",
                    150,
                    8,
                ),
            ],
        )

        connection.commit()

    finally:

        connection.close()

    return path


@pytest.fixture
def client(monkeypatch, snapshot_database):

    token = secrets.token_urlsafe(48)

    monkeypatch.setenv(
        "INFINITE_REPORT_API_TOKEN",
        token,
    )

    @contextmanager
    def isolated_connection():

        with read_only_database(
            snapshot_database
        ) as connection:

            yield connection

    monkeypatch.setattr(
        snapshots,
        "read_only_database",
        isolated_connection,
    )

    with TestClient(
        app,
        base_url="http://127.0.0.1",
        headers={"X-API-Key": token},
    ) as test_client:

        yield test_client


def test_list_snapshots(client):

    result = client.get("/api/snapshots")

    assert result.status_code == 200

    data = result.json()

    assert data["total"] == 2
    assert data["latest_run_id"] == 2

    assert [
        item["run_id"]
        for item in data["snapshots"]
    ] == [2, 1]


def test_latest_snapshot(client):

    result = client.get("/api/snapshots/latest")

    assert result.status_code == 200

    data = result.json()

    assert data["run_id"] == 2
    assert data["sales_row_count"] == 150
    assert data["returns_row_count"] == 8


def test_specific_snapshot(client):

    result = client.get("/api/snapshots/1")

    assert result.status_code == 200

    data = result.json()

    assert data["run_id"] == 1
    assert data["sales_row_count"] == 100
    assert data["returns_row_count"] == 5


def test_missing_snapshot(client):

    result = client.get("/api/snapshots/999")

    assert result.status_code == 404


@pytest.mark.parametrize(
    "run_id",
    ["0", "-1", "invalid"],
)
def test_invalid_snapshot_id(client, run_id):

    result = client.get(
        f"/api/snapshots/{run_id}"
    )

    assert result.status_code == 422


def test_local_timezone_conversion(client):

    result = client.get("/api/snapshots/1")

    assert result.status_code == 200

    assert result.json()["loaded_at_local"] == (
        "2026-01-01T11:30:00+05:30"
    )


def test_database_read_only(snapshot_database):

    with read_only_database(
        snapshot_database
    ) as connection:

        with pytest.raises(
            sqlite3.OperationalError
        ):

            connection.execute(
                "DELETE FROM pipeline_runs"
            )


def test_database_unchanged(
    client,
    snapshot_database,
):

    before = hashlib.sha256(
        snapshot_database.read_bytes()
    ).hexdigest()

    for endpoint in (
        "/api/snapshots",
        "/api/snapshots/latest",
        "/api/snapshots/1",
    ):

        assert client.get(
            endpoint
        ).status_code == 200

    after = hashlib.sha256(
        snapshot_database.read_bytes()
    ).hexdigest()

    assert before == after


def test_database_unavailable(client, monkeypatch):

    @contextmanager
    def unavailable_database():

        raise FileNotFoundError(
            "Test database unavailable"
        )

        yield

    monkeypatch.setattr(
        snapshots,
        "read_only_database",
        unavailable_database,
    )

    assert client.get(
        "/api/snapshots"
    ).status_code == 503
