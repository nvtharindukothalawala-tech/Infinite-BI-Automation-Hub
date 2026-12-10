import pytest

from fastapi.testclient import TestClient
from unittest.mock import patch

from backend.app.main import app
from backend.app.config import API_TOKEN_ENVIRONMENT_VARIABLE


TOKEN = "historical-security-test-token-1234567890"

URL = "/api/snapshots/daily/2026-12-09/confirm"

FLAGS = (
    "INFINITE_DAILY_IMPORT_ENABLED",
    "INFINITE_FINANCIAL_REVIEW_ENABLED",
    "INFINITE_DAILY_CLOSING_CONFIRM_ENABLED",
)


@pytest.fixture
def client(monkeypatch):

    monkeypatch.setenv(
        API_TOKEN_ENVIRONMENT_VARIABLE,
        TOKEN,
    )

    for flag in FLAGS:
        monkeypatch.setenv(flag, "true")

    with TestClient(
        app,
        base_url="http://127.0.0.1",
    ) as test_client:

        yield test_client


@pytest.mark.parametrize("token", [None, "incorrect-token"])
def test_closing_requires_authentication(client, token):

    headers = {"X-API-Key": token} if token else {}

    with patch(
        "backend.app.services.snapshots.confirm_daily_closing"
    ) as service:

        response = client.post(
            URL,
            headers=headers,
            json={
                "run_id": 24,
                "source_confirmed": True,
            },
        )

        assert response.status_code == 401
        service.assert_not_called()


@pytest.mark.parametrize("flag", FLAGS)
def test_closing_requires_all_feature_flags(
    client, monkeypatch, flag
):

    monkeypatch.setenv(flag, "false")

    with patch(
        "backend.app.services.snapshots.confirm_daily_closing"
    ) as service:

        response = client.post(
            URL,
            headers={"X-API-Key": TOKEN},
            json={
                "run_id": 24,
                "source_confirmed": True,
            },
        )

        assert response.status_code == 403
        service.assert_not_called()


@pytest.mark.parametrize(
    "payload",
    [
        {"run_id": 24, "source_confirmed": False},
        {"run_id": 24},
        {"run_id": 0, "source_confirmed": True},
        {"run_id": -1, "source_confirmed": True},
        {"run_id": "24", "source_confirmed": True},
        {"run_id": 24, "source_confirmed": "true"},
        {
            "run_id": 24,
            "source_confirmed": True,
            "distribution_enabled": True,
        },
    ],
)
def test_invalid_closing_requests(client, payload):

    with patch(
        "backend.app.services.snapshots.confirm_daily_closing"
    ) as service:

        response = client.post(
            URL,
            headers={"X-API-Key": TOKEN},
            json=payload,
        )

        assert response.status_code == 422
        service.assert_not_called()


@pytest.mark.parametrize(
    "path",
    [
        "/api/snapshots/daily/2026-12-09/candidates",
        "/api/snapshots/daily/2026-12-09/24/verify",
    ],
)
def test_historical_read_requires_authentication(client, path):

    with patch(
        "backend.app.services.snapshots.list_daily_snapshot_candidates"
    ) as candidates, patch(
        "backend.app.services.snapshots.verify_daily_snapshot"
    ) as verification:

        response = client.get(path)

        assert response.status_code == 401

        candidates.assert_not_called()
        verification.assert_not_called()
