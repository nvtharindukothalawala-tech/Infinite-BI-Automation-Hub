"""Batch API regression tests using fictional archives."""

import hashlib
import json
import secrets

import pytest

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services import batches


@pytest.fixture
def resources(tmp_path):

    incoming = tmp_path / "incoming"
    archive = tmp_path / "archive"
    lock = tmp_path / "processing.lock"

    incoming.mkdir()
    archive.mkdir()

    for number in (1, 2):

        batch_id = f"fictional_batch_{number}"

        directory = (
            archive / "2026-01-02" / batch_id
        )

        directory.mkdir(parents=True)

        manifest = {
            "schema_version": 1,
            "batch_id": batch_id,
            "report_date": "2026-01-02",
            "run_id": 1,
            "status": "COMPLETED",
            "report_status": "DEVELOPMENT ONLY",
            "started_at_utc":
                f"2026-01-02T0{number + 5}:00:00+00:00",
            "completed_at_utc":
                f"2026-01-02T0{number + 5}:00:10+00:00",
            "database_status": "ALREADY_LOADED",
            "source_completeness_verified": False,
            "sales_rows": 100,
            "returns_rows": 5,
            "reports": [],
            "incoming_cleanup": "COMPLETED",
        }

        (directory / "manifest.json").write_text(
            json.dumps(manifest),
            encoding="utf-8",
        )

    return {
        "incoming": incoming,
        "archive": archive,
        "lock": lock,
    }


@pytest.fixture
def client(monkeypatch, resources):

    token = secrets.token_urlsafe(48)

    monkeypatch.setenv(
        "INFINITE_REPORT_API_TOKEN",
        token,
    )

    monkeypatch.setattr(
        batches,
        "INCOMING_DIR",
        resources["incoming"],
    )

    monkeypatch.setattr(
        batches,
        "ARCHIVE_DIR",
        resources["archive"],
    )

    monkeypatch.setattr(
        batches,
        "LOCK_PATH",
        resources["lock"],
    )

    monkeypatch.setattr(
        batches,
        "get_report_date",
        lambda: "2026-01-02",
    )

    with TestClient(
        app,
        base_url="http://127.0.0.1",
        headers={"X-API-Key": token},
    ) as test_client:

        yield test_client


def test_empty_batch_status(client):

    result = client.get("/api/batches/status")

    assert result.status_code == 200

    data = result.json()

    assert data["readiness_status"] == "EMPTY"
    assert data["incoming_file_count"] == 0
    assert data["ready"] is False


def test_batch_history(client):

    result = client.get("/api/batches/history")

    assert result.status_code == 200

    data = result.json()

    assert data["total"] == 2

    assert data["status_counts"] == {
        "COMPLETED": 2,
    }

    assert data["unreadable_manifest_count"] == 0


def test_latest_batch(client):

    result = client.get("/api/batches/latest")

    assert result.status_code == 200

    data = result.json()

    assert data["batch_id"] == "fictional_batch_2"
    assert data["run_id"] == 1


@pytest.mark.parametrize(
    "state",
    [
        "EMPTY",
        "WAITING_UNSTABLE",
        "REVIEW_REQUIRED",
        "WAITING_FOR_PAIR",
        "WAITING_FILE_AGE",
        "WAITING_CONFIRMATION",
        "INVALID_CONFIRMATION",
        "READY",
    ],
)
def test_readiness_states(
    client,
    monkeypatch,
    state,
):

    monkeypatch.setattr(
        batches,
        "check_readiness",
        lambda **kwargs: (state, None),
    )

    result = client.get("/api/batches/status")

    assert result.status_code == 200

    data = result.json()

    assert data["readiness_status"] == state

    assert data["ready"] == (state == "READY")

    assert data["batch_execution_enabled"] is False


def test_processing_lock(client, resources):

    resources["lock"].touch()

    result = client.get("/api/batches/status")

    assert result.status_code == 200

    data = result.json()

    assert data["readiness_status"] == "LOCKED"
    assert data["processing_lock_present"] is True
    assert data["ready"] is False


def test_missing_incoming_directory(
    client,
    resources,
):

    resources["incoming"].rmdir()

    result = client.get("/api/batches/status")

    assert result.status_code == 200

    assert result.json()["readiness_status"] == (
        "DIRECTORY_UNAVAILABLE"
    )

    assert not resources["incoming"].exists()


def test_batch_processing_blocked(client):

    result = client.post(
        "/api/batches/process",
        json={"confirmed": True},
    )

    assert result.status_code == 403


def test_missing_archive(client, monkeypatch, tmp_path):

    monkeypatch.setattr(
        batches,
        "ARCHIVE_DIR",
        tmp_path / "missing_archive",
    )

    result = client.get("/api/batches/history")

    assert result.status_code == 503


def test_empty_archive(client, monkeypatch, tmp_path):

    empty_archive = tmp_path / "empty_archive"

    empty_archive.mkdir()

    monkeypatch.setattr(
        batches,
        "ARCHIVE_DIR",
        empty_archive,
    )

    result = client.get("/api/batches/history")

    assert result.status_code == 200
    assert result.json()["total"] == 0

    assert client.get(
        "/api/batches/latest"
    ).status_code == 404


def test_corrupt_manifest(client, resources):

    directory = (
        resources["archive"]
        / "2026-01-02"
        / "corrupted_batch"
    )

    directory.mkdir(parents=True)

    (directory / "manifest.json").write_text(
        "invalid-json",
        encoding="utf-8",
    )

    result = client.get("/api/batches/history")

    assert result.status_code == 200

    assert result.json()[
        "unreadable_manifest_count"
    ] == 1

    assert client.get(
        "/api/batches/latest"
    ).status_code == 409


def test_latest_failed_batch_not_hidden(
    client,
    resources,
):

    directory = (
        resources["archive"]
        / "2026-01-02"
        / "fictional_failed_batch"
    )

    directory.mkdir(parents=True)

    manifest = {
        "schema_version": 1,
        "batch_id": "fictional_failed_batch",
        "report_date": "2026-01-02",
        "status": "FAILED",
        "started_at_utc":
            "2026-01-02T08:00:00+00:00",
    }

    (directory / "manifest.json").write_text(
        json.dumps(manifest),
        encoding="utf-8",
    )

    result = client.get("/api/batches/latest")

    assert result.status_code == 200

    assert result.json()["status"] == "FAILED"


def test_archive_unchanged(client, resources):

    def fingerprint():

        return {
            str(path): hashlib.sha256(
                path.read_bytes()
            ).hexdigest()

            for path in resources["archive"].rglob(
                "manifest.json"
            )
        }

    before = fingerprint()

    for endpoint in (
        "/api/batches/status",
        "/api/batches/history",
        "/api/batches/latest",
    ):

        assert client.get(
            endpoint
        ).status_code == 200

    assert client.post(
        "/api/batches/process"
    ).status_code == 403

    assert before == fingerprint()
