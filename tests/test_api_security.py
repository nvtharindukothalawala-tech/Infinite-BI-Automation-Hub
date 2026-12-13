"""Regression tests for local API security."""

import secrets

import pytest

from fastapi.testclient import TestClient

from backend.app.main import app


PROTECTED_ENDPOINTS = [
    "/api/system/status",
    "/api/snapshots",
    "/api/snapshots/latest",
    "/api/snapshots/1",
    "/api/snapshots/1/dates",
    "/api/revenue/daily?run_id=1&report_date=2026-01-01",
    "/api/revenue/brands?run_id=1&report_date=2026-01-01",
    "/api/revenue/groups?run_id=1&report_date=2026-01-01",
    "/api/reports/latest?report_date=2026-01-01",
    "/api/reports/image?report_date=2026-01-01&batch_id=demo",
    "/api/reports/download?report_date=2026-01-01&batch_id=demo",
    "/api/deliveries",
    "/api/deliveries/latest",
    "/api/deliveries/demo",
    "/api/batches/status",
    "/api/batches/history",
    "/api/batches/latest",
]


RESTRICTED_OPERATIONS = [
    "/api/deliveries/prepare",
    "/api/deliveries/confirm",
    "/api/batches/process",
]


@pytest.fixture
def token(monkeypatch):

    value = secrets.token_urlsafe(48)

    monkeypatch.setenv(
        "INFINITE_REPORT_API_TOKEN",
        value,
    )

    return value


@pytest.fixture
def client(token):

    with TestClient(
        app,
        base_url="http://127.0.0.1",
    ) as test_client:

        yield test_client


@pytest.mark.parametrize(
    "endpoint",
    [
        "/",
        "/api/health",
        "/docs",
        "/redoc",
        "/openapi.json",
    ],
)
def test_public_endpoints(client, endpoint):

    assert client.get(endpoint).status_code == 200


@pytest.mark.parametrize(
    "endpoint",
    PROTECTED_ENDPOINTS,
)
def test_missing_token(client, endpoint):

    assert client.get(endpoint).status_code == 401


@pytest.mark.parametrize(
    "endpoint",
    PROTECTED_ENDPOINTS,
)
def test_invalid_token(client, endpoint):

    result = client.get(
        endpoint,
        headers={"X-API-Key": "invalid-token"},
    )

    assert result.status_code == 401


@pytest.mark.parametrize(
    "endpoint",
    RESTRICTED_OPERATIONS,
)
def test_unauthorized_write(client, endpoint):

    assert client.post(endpoint).status_code == 401


@pytest.mark.parametrize(
    "endpoint",
    RESTRICTED_OPERATIONS,
)
def test_authorized_write_remains_blocked(
    client,
    token,
    endpoint,
):

    result = client.post(
        endpoint,
        headers={"X-API-Key": token},
        json={"confirmed": True},
    )

    assert result.status_code == 403


def test_missing_server_token(client, monkeypatch):

    monkeypatch.delenv(
        "INFINITE_REPORT_API_TOKEN",
        raising=False,
    )

    result = client.get("/api/snapshots")

    assert result.status_code == 503


def test_short_server_token(client, monkeypatch):

    monkeypatch.setenv(
        "INFINITE_REPORT_API_TOKEN",
        "short-token",
    )

    result = client.get("/api/snapshots")

    assert result.status_code == 503


def test_untrusted_host(client):

    result = client.get(
        "/api/health",
        headers={"Host": "untrusted.example"},
    )

    assert result.status_code == 400


def test_security_headers(client):

    result = client.get("/api/health")

    expected = {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "Cache-Control": "no-store",
        "Permissions-Policy":
            "camera=(), microphone=(), geolocation=()",
    }

    for key, value in expected.items():

        assert result.headers[key] == value


def test_cross_origin_restrictions(client):

    result = client.get(
        "/api/health",
        headers={"Origin": "https://untrusted.example"},
    )

    assert (
        "Access-Control-Allow-Origin"
        not in result.headers
    )


def test_health_safety_settings(client):

    result = client.get("/api/health")

    data = result.json()

    assert data["status"] == "healthy"
    assert data["distribution_enabled"] is False
    assert data["batch_execution_enabled"] is False


def test_openapi_documentation(client):

    schema = client.get("/openapi.json").json()

    operations = []

    for path, definitions in schema["paths"].items():

        for method, operation in definitions.items():

            if method in ("get", "post"):

                operations.append(
                    (path, method, operation)
                )

    assert len(operations) == 50
    assert "post" in schema["paths"]["/api/whatsapp/accounts/{id}/report-prepare"]

    historical_endpoints = {
        (
            "/api/snapshots/daily/{business_date}/candidates",
            "get",
        ),
        (
            "/api/snapshots/daily/{business_date}/{run_id}/verify",
            "get",
        ),
        (
            "/api/snapshots/daily/{business_date}/confirm",
            "post",
        ),
    }

    documented = {
        (path, method): operation
        for path, method, operation in operations
    }

    assert historical_endpoints.issubset(documented)

    for endpoint in historical_endpoints:
        assert {"LocalAPIAccess": []} in documented[endpoint].get(
            "security", []
        )

    expected_whatsapp_operations = {
        ("/api/whatsapp/status", "get"),
        ("/api/whatsapp/groups", "get"),
        ("/api/whatsapp/test-delivery", "post"),
        ("/api/whatsapp/history", "get"),
        ("/api/whatsapp/report-delivery", "post"),
        ("/api/whatsapp/accounts", "get"),
        ("/api/whatsapp/accounts", "post"),
        ("/api/whatsapp/accounts/{id}/status", "get"),
        ("/api/whatsapp/accounts/{id}/qr", "get"),
        ("/api/whatsapp/accounts/{id}/qr-image", "get"),
        ("/api/whatsapp/accounts/{id}/select", "post"),
        ("/api/whatsapp/accounts/{id}/groups", "get"),
        ("/api/whatsapp/accounts/{id}/groups/approve", "post"),
        ("/api/whatsapp/accounts/{id}/groups/revoke", "post"),
        ("/api/whatsapp/accounts/{id}/report-prepare", "post"),
        ("/api/whatsapp/accounts/{id}/report-send", "post"),
        ("/api/whatsapp/accounts/{id}/delivery-claim", "post"),
        ("/api/whatsapp/accounts/{id}/connect", "post"),
        ("/api/whatsapp/accounts/{id}/disconnect", "post"),
        ("/api/whatsapp/accounts/{id}/reconnect", "post"),
    }

    actual_whatsapp_operations = {
        (path, method)
        for path, method, operation in operations
        if path.startswith("/api/whatsapp/")
    }

    assert actual_whatsapp_operations == expected_whatsapp_operations

    for path, method, operation in operations:
        if (path, method) in expected_whatsapp_operations:
            assert {"LocalAPIAccess": []} in operation.get(
                "security", []
            )


    assert sum(
        bool(operation.get("security"))
        for _, _, operation in operations
    ) == 48

    for path, _, operation in operations:

        expected = path not in (
            "/",
            "/api/health",
        )

        assert bool(
            operation.get("security")
        ) == expected

    assert len(schema["tags"]) == 9

    expected_tags = {
        "General",
        "Health",
        "System",
        "Snapshots",
        "Revenue Analytics",
        "Reports",
        "Delivery Management",
        "Batch Processing",
        "WhatsApp",
    }

    actual_tags = {
        tag["name"] for tag in schema["tags"]
    }

    assert actual_tags == expected_tags

    assert schema["components"][
        "securitySchemes"
    ]["LocalAPIAccess"]["name"] == "X-API-Key"
