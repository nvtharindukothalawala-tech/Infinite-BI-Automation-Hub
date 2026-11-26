"""Delivery API regression tests with isolated SQLite data."""

import hashlib
import secrets
import sqlite3

import pytest

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services import deliveries


DELIVERY_KEY = "2026-01-02:run:1"

TIMESTAMP = "2026-01-02T06:00:00+00:00"


@pytest.fixture
def delivery_database(tmp_path):

    path = tmp_path / "delivery_history.db"

    connection = sqlite3.connect(path)

    try:

        connection.executescript("""
            CREATE TABLE deliveries (
                delivery_key TEXT PRIMARY KEY,
                report_date TEXT,
                run_id INTEGER,
                batch_id TEXT,
                filename TEXT,
                sha256 TEXT,
                report_status TEXT,
                delivery_status TEXT,
                distribution_enabled INTEGER,
                created_at_utc TEXT,
                updated_at_utc TEXT,
                prepared_at_utc TEXT,
                sent_at_utc TEXT,
                destination TEXT,
                notes TEXT
            );

            CREATE TABLE notification_events (
                delivery_key TEXT PRIMARY KEY,
                status TEXT,
                created_at_utc TEXT,
                updated_at_utc TEXT
            );
        """)

        connection.execute(
            """
            INSERT INTO deliveries
            VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?
            )
            """,
            (
                DELIVERY_KEY,
                "2026-01-02",
                1,
                "fictional_batch",
                "fictional_report.png",
                "a" * 64,
                "DEVELOPMENT ONLY",
                "BLOCKED",
                0,
                TIMESTAMP,
                TIMESTAMP,
                None,
                None,
                None,
                None,
            ),
        )

        connection.execute(
            """
            INSERT INTO notification_events
            VALUES (?, ?, ?, ?)
            """,
            (
                DELIVERY_KEY,
                "LAUNCHED",
                TIMESTAMP,
                TIMESTAMP,
            ),
        )

        connection.commit()

    finally:

        connection.close()

    return path


@pytest.fixture
def client(monkeypatch, delivery_database):

    token = secrets.token_urlsafe(48)

    monkeypatch.setenv(
        "INFINITE_REPORT_API_TOKEN",
        token,
    )

    monkeypatch.setattr(
        deliveries,
        "DELIVERY_DB",
        delivery_database,
    )

    with TestClient(
        app,
        base_url="http://127.0.0.1",
        headers={"X-API-Key": token},
    ) as test_client:

        yield test_client


def test_delivery_history(client):

    result = client.get("/api/deliveries")

    assert result.status_code == 200

    data = result.json()

    assert data["total"] == 1
    assert data["summary"]["blocked"] == 1

    assert sum(
        data["summary"].values()
    ) == data["total"]


def test_latest_delivery(client):

    result = client.get("/api/deliveries/latest")

    assert result.status_code == 200

    data = result.json()

    assert data["delivery_key"] == DELIVERY_KEY
    assert data["delivery_status"] == "BLOCKED"


def test_specific_delivery(client):

    result = client.get(
        f"/api/deliveries/{DELIVERY_KEY}"
    )

    assert result.status_code == 200

    assert result.json()["run_id"] == 1


def test_unknown_delivery(client):

    result = client.get(
        "/api/deliveries/unknown-record"
    )

    assert result.status_code == 404


def test_notification_status(client):

    data = client.get(
        "/api/deliveries/latest"
    ).json()

    assert data["notification_status"] == "LAUNCHED"


def test_delivery_safety(client):

    data = client.get(
        "/api/deliveries/latest"
    ).json()

    assert data["distribution_enabled"] is False

    assert data["delivery_actions_enabled"] is False

    assert data["report_status"] == "DEVELOPMENT ONLY"

    assert data["prepared_at_utc"] is None
    assert data["sent_at_utc"] is None


@pytest.mark.parametrize(
    "action",
    ["prepare", "confirm"],
)
def test_delivery_actions_blocked(client, action):

    result = client.post(
        f"/api/deliveries/{action}",
        json={
            "delivery_key": DELIVERY_KEY,
            "confirmed": True,
        },
    )

    assert result.status_code == 403


def test_empty_delivery_database(
    client,
    delivery_database,
):

    connection = sqlite3.connect(delivery_database)

    try:

        connection.execute(
            "DELETE FROM notification_events"
        )

        connection.execute(
            "DELETE FROM deliveries"
        )

        connection.commit()

    finally:

        connection.close()

    data = client.get(
        "/api/deliveries"
    ).json()

    assert data["total"] == 0

    assert client.get(
        "/api/deliveries/latest"
    ).status_code == 404


def test_delivery_without_notification(
    client,
    delivery_database,
):

    connection = sqlite3.connect(delivery_database)

    try:

        connection.execute(
            "DELETE FROM notification_events"
        )

        connection.commit()

    finally:

        connection.close()

    result = client.get("/api/deliveries/latest")

    assert result.status_code == 200

    assert result.json()["notification_status"] is None


def test_database_unavailable(client, monkeypatch, tmp_path):

    monkeypatch.setattr(
        deliveries,
        "DELIVERY_DB",
        tmp_path / "missing.db",
    )

    assert client.get(
        "/api/deliveries"
    ).status_code == 503


def test_delivery_database_unchanged(
    client,
    delivery_database,
):

    before = hashlib.sha256(
        delivery_database.read_bytes()
    ).hexdigest()

    for endpoint in (
        "/api/deliveries",
        "/api/deliveries/latest",
        f"/api/deliveries/{DELIVERY_KEY}",
    ):

        assert client.get(
            endpoint
        ).status_code == 200

    for action in ("prepare", "confirm"):

        assert client.post(
            f"/api/deliveries/{action}"
        ).status_code == 403

    after = hashlib.sha256(
        delivery_database.read_bytes()
    ).hexdigest()

    assert before == after
