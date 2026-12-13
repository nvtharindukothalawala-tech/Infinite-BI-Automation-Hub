"""Account endpoint tests: all service HTTP access is mocked."""
import io
import json
import urllib.request
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services import whatsapp_accounts as transport

ID = "01234567-89ab-4cde-8123-456789abcdef"
BASE = "/api/whatsapp/accounts"
PNG_FIXTURE = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAACAAAAAgAQAAAABbAUdZAAAAEUlEQVR4nGP8z8DAwMQwaAkAswEBPxOv44gAAAAASUVORK5CYII='
TOKEN = "backend-test-" + "a" * 32
INTERNAL = "internal-test-" + "b" * 32
ACCOUNT = dict(id=ID, label="Demo", status="disconnected", connected=False,
               authenticated=False, qrReady=False, initializing=False)
CASES = [
    ("GET", BASE, "list", None),
    ("POST", BASE, "create", {"label": "Demo"}),
    ("GET", f"{BASE}/{ID}/status", "status", None),
    ("GET", f"{BASE}/{ID}/qr", "qr", None),
    ("GET", f"{BASE}/{ID}/qr-image", "qr-image", None),
    ("GET", f"{BASE}/{ID}/groups", "groups", None),
    *[("POST", f"{BASE}/{ID}/{op}", op, {"groupId": "123@g.us"}) for op in ("groups/approve", "groups/revoke")],
    *[("POST", f"{BASE}/{ID}/{op}", op, {}) for op in
      ("connect", "disconnect", "reconnect", "select")],
]


@pytest.fixture
def setup(monkeypatch):
    for key in transport.DELIVERY_FLAGS:
        monkeypatch.setenv(key, "false")
    for key, value in {
        "WHATSAPP_V2_ACCOUNT_MODE": "true",
        "INFINITE_TRUSTED_WORKSTATION_MODE": "true",
        "INFINITE_RUNTIME_PROFILE": "local",
        "WHATSAPP_SERVICE_URL": transport.SERVICE_URL,
        "WHATSAPP_INTERNAL_API_TOKEN": INTERNAL,
        "INFINITE_REPORT_API_TOKEN": TOKEN,
    }.items():
        monkeypatch.setenv(key, value)
    build = Mock(side_effect=AssertionError("Unexpected network access"))
    monkeypatch.setattr(urllib.request, "build_opener", build)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        yield client, build


def call(client, method, path, body, token=TOKEN):
    kwargs = {"headers": {"X-API-Key": token}} if token else {}
    if body is not None:
        kwargs["json"] = body
    return client.request(method, path, **kwargs)


@pytest.mark.parametrize("method,path,operation,body", CASES)
@pytest.mark.parametrize("token", [None, "wrong-token"])
def test_unauthorized(setup, method, path, operation, body, token):
    client, build = setup
    assert call(client, method, path, body, token).status_code == 401
    build.assert_not_called()


@pytest.mark.parametrize("method,path,operation,body", CASES)
def test_disabled(setup, monkeypatch, method, path, operation, body):
    client, build = setup
    monkeypatch.setenv("WHATSAPP_V2_ACCOUNT_MODE", "false")
    assert call(client, method, path, body).status_code == 403
    build.assert_not_called()


@pytest.mark.parametrize("method,path,operation,body", CASES)
def test_success(setup, method, path, operation, body):
    client, build = setup
    public = {"id": ID, "label": "Demo"} if operation == "create" else ACCOUNT
    expected = {"account": public}
    raw = {"account": dict(ACCOUNT, private="hidden")}
    if operation == "list":
        expected = {"accounts": [ACCOUNT], "activeAccountId": ID}
        raw = {"accounts": [dict(ACCOUNT, private="hidden")], "activeAccountId": ID}
    if operation == "qr":
        expected = raw = {"qrAvailable": True, "qr": "fictional,qr,value"}
    if operation == "select":
        expected = {"activeAccount": {"id": ID, "label": "Demo"}}
        raw = {"activeAccount": dict(ACCOUNT, private="hidden")}
    if operation == "qr-image":
        expected = raw = {"id": ID, "qrAvailable": True, "image": PNG_FIXTURE}
    if operation == "groups":
        expected = raw = {"id": ID, "groups": [{"id": "123@g.us", "name": "Demo", "approved": True}], "approvedGroupIds": ["123@g.us", "456@g.us"]}
    if operation in ("groups/approve", "groups/revoke"):
        expected = raw = {"id": ID, "groupId": "123@g.us", "approved": operation == "groups/approve"}
    response = io.BytesIO(json.dumps(raw).encode())
    response.status = 201 if operation == "create" else 200
    opener = Mock()
    opener.open.return_value = response
    build.side_effect = None
    build.return_value = opener
    result = call(client, method, path, body)
    assert result.status_code == response.status
    assert result.json() == expected
    assert result.headers["cache-control"] == "no-store"
    request = opener.open.call_args.args[0]
    assert request.full_url == transport.SERVICE_URL + path
    assert request.get_method() == method
    assert request.get_header("X-whatsapp-token") == INTERNAL
    assert opener.open.call_count == 1


@pytest.mark.parametrize("body", [
    {}, {"label": 12}, {"label": ""}, {"label": "a" * 81},
    {"label": "Demo", "extra": True},
])
def test_invalid_create(setup, body):
    client, build = setup
    assert call(client, "POST", BASE, body).status_code == 422
    build.assert_not_called()


@pytest.mark.parametrize("operation", ["status", "qr", "qr-image", "connect", "disconnect", "reconnect", "select"])
def test_invalid_id(setup, operation):
    client, build = setup
    method = "GET" if operation in ("status", "qr", "qr-image") else "POST"
    assert call(client, method, f"{BASE}/invalid/{operation}", None).status_code == 400
    build.assert_not_called()


@pytest.mark.parametrize("operation", ["connect", "disconnect", "reconnect", "select"])
def test_extra_operation_fields(setup, operation):
    client, build = setup
    assert call(client, "POST", f"{BASE}/{ID}/{operation}", {"send": True}).status_code == 422
    build.assert_not_called()


@pytest.mark.parametrize("method,path", [
    ("GET", f"{BASE}/{ID}/send"),
    ("POST", f"{BASE}/{ID}/send"),
])
def test_out_of_scope(setup, method, path):
    client, build = setup
    assert call(client, method, path, None).status_code == 404
    build.assert_not_called()


def test_qr_wrong_method(setup):
    client, build = setup
    assert call(client, "POST", f"{BASE}/{ID}/qr", {}).status_code == 405
    build.assert_not_called()


def test_qr_blocked_when_delivery_enabled(setup, monkeypatch):
    client, build = setup
    monkeypatch.setenv("WHATSAPP_GATEWAY_ENABLED", "true")
    result = call(client, "GET", f"{BASE}/{ID}/qr", None)
    assert result.status_code == 403
    assert result.headers["cache-control"] == "no-store"
    build.assert_not_called()


def test_qr_image_wrong_method(setup):
    client, build = setup
    assert call(client, "POST", f"{BASE}/{ID}/qr-image", {}).status_code == 405
    build.assert_not_called()


@pytest.mark.parametrize("operation", ["groups/approve", "groups/revoke"])
@pytest.mark.parametrize("body,code", [({}, 422), ({"groupId": 123}, 422), ({"groupId": "123@g.us", "send": True}, 422), ({"groupId": "123@c.us"}, 400), ({"groupId": "123@g.us\n"}, 400)])
def test_invalid_group_permission(setup, operation, body, code):
    client, build = setup
    assert call(client, "POST", f"{BASE}/{ID}/{operation}", body).status_code == code
    build.assert_not_called()


@pytest.mark.parametrize("token", [None, "wrong-token"])
def test_report_prepare_requires_api_key(setup, token):
    client, build = setup
    body = {"report_date": "2026-12-13", "batch_id": "fictional", "group_id": "123@g.us", "caption": "Fictional", "approved": True, "source_confirmed": True}
    assert call(client, "POST", f"{BASE}/{ID}/report-prepare", body, token).status_code == 401
    build.assert_not_called()
