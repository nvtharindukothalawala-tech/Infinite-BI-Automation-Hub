"""Mock-only tests; no account registry, browser or external service required."""
import io
import json
import urllib.request
from unittest.mock import Mock
from urllib.error import HTTPError, URLError

import pytest
from fastapi import HTTPException
from backend.app.services import whatsapp_accounts as transport

ID = "01234567-89ab-4cde-8123-456789abcdef"
PNG_FIXTURE = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAACAAAAAgAQAAAABbAUdZAAAAEUlEQVR4nGP8z8DAwMQwaAkAswEBPxOv44gAAAAASUVORK5CYII='
TOKEN = "test-" + "a" * 32
ACCOUNT = dict(id=ID, label="Demo", status="disconnected", connected=False,
               authenticated=False, qrReady=False, initializing=False)


@pytest.fixture(autouse=True)
def environment(monkeypatch):
    monkeypatch.delenv("WHATSAPP_V2_REPORT_DELIVERY_ENABLED", raising=False)
    for key in transport.DELIVERY_FLAGS:
        monkeypatch.setenv(key, "false")
    for key, value in {
        "WHATSAPP_V2_ACCOUNT_MODE": "true",
        "INFINITE_TRUSTED_WORKSTATION_MODE": "true",
        "INFINITE_RUNTIME_PROFILE": "local",
        "WHATSAPP_SERVICE_URL": transport.SERVICE_URL,
        "WHATSAPP_INTERNAL_API_TOKEN": TOKEN,
    }.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(urllib.request, "build_opener", Mock(side_effect=AssertionError("Unexpected network access")))


def mocked(monkeypatch, payload, status=200):
    response = io.BytesIO(json.dumps(payload).encode())
    response.status = status
    opener = Mock()
    opener.open.return_value = response
    build = Mock(return_value=opener)
    monkeypatch.setattr(urllib.request, "build_opener", build)
    return opener, build


@pytest.mark.parametrize("operation,method,suffix,timeout", [
    ("list", "GET", "", 5), ("create", "POST", "", 10),
    ("status", "GET", "/status", 5), ("qr", "GET", "/qr", 5), ("qr-image", "GET", "/qr-image", 5), ("connect", "POST", "/connect", 195),
    ("select", "POST", "/select", 10),
    ("disconnect", "POST", "/disconnect", 60), ("reconnect", "POST", "/reconnect", 255),
])
def test_allowlisted_requests(monkeypatch, operation, method, suffix, timeout):
    kwargs = {} if operation in ("list", "create") else {"account_id": ID}
    payload = {"account": dict(ACCOUNT, private="secret")}
    if operation == "list":
        payload = {"accounts": [dict(ACCOUNT, private="secret")], "activeAccountId": ID}
    if operation == "qr":
        payload = {"qrAvailable": True, "qr": "fictional,qr,value"}
    if operation == "qr-image":
        payload = {"id": ID, "qrAvailable": True, "image": PNG_FIXTURE}
    if operation == "select":
        payload = {"activeAccount": dict(ACCOUNT, private="secret")}
    if operation == "create":
        kwargs["label"] = " Demo "
    opener, build = mocked(monkeypatch, payload, 201 if operation == "create" else 200)
    result = transport.account_request(operation, **kwargs)
    request = opener.open.call_args.args[0]
    assert request.full_url == transport.SERVICE_URL + transport.ACCOUNT_PATH + ("/" + ID if suffix else "") + suffix
    assert request.get_method() == method
    assert request.get_header("X-whatsapp-token") == TOKEN
    assert opener.open.call_args.kwargs == {"timeout": timeout}
    assert "private" not in str(result)
    assert build.call_args.args[0].proxies == {}
    assert build.call_args.args[1].redirect_request(request, None, 302, "Found", {}, "https://example.invalid") is None
    if operation in ("qr", "qr-image"):
        assert result == payload
        assert request.data is None
    if operation == "select":
        assert json.loads(request.data) == {}
        assert result == {"activeAccount": {"id": ID, "label": "Demo"}}
    if operation == "create":
        assert json.loads(request.data) == {"label": "Demo"}
        assert result == {"account": {"id": ID, "label": "Demo"}}


@pytest.mark.parametrize("key,value", [
    ("WHATSAPP_V2_ACCOUNT_MODE", "false"), ("INFINITE_TRUSTED_WORKSTATION_MODE", "false"),
    ("INFINITE_RUNTIME_PROFILE", "isolated"), ("WHATSAPP_SERVICE_URL", "http://example.invalid"),
    ("WHATSAPP_INTERNAL_API_TOKEN", "short"), ("WHATSAPP_INTERNAL_API_TOKEN", "a" * 32 + "\n"),
    *[(key, "true") for key in transport.DELIVERY_FLAGS],
])
def test_configuration_rejected(monkeypatch, key, value):
    monkeypatch.setenv(key, value)
    with pytest.raises(HTTPException):
        transport.account_request("list")
    urllib.request.build_opener.assert_not_called()


@pytest.mark.parametrize("operation,kwargs", [
    ("qr", {"account_id": "../qr"}), ("select", {"account_id": "invalid"}), ("send", {}),
    ("status", {"account_id": "../health"}), ("list", {"account_id": ID}),
    ("create", {"label": " "}), ("create", {"label": "a" * 81}),
    ("create", {"label": "\U0001f600" * 41}), ("connect", {"account_id": ID, "label": "x"}),
])
def test_invalid_requests(operation, kwargs):
    with pytest.raises(HTTPException) as result:
        transport.account_request(operation, **kwargs)
    assert result.value.status_code == 400
    urllib.request.build_opener.assert_not_called()


@pytest.mark.parametrize("payload", [
    {"accounts": [ACCOUNT, ACCOUNT], "activeAccountId": None},
    {"accounts": [], "activeAccountId": ID},
    {"accounts": [dict(ACCOUNT, connected=True)], "activeAccountId": None},
    {"accounts": [dict(ACCOUNT, initializing=1)], "activeAccountId": None},
    {"accounts": []},
])
def test_invalid_list(monkeypatch, payload):
    mocked(monkeypatch, payload)
    with pytest.raises(HTTPException) as result:
        transport.account_request("list")
    assert result.value.status_code == 503


def test_wrong_identity(monkeypatch):
    mocked(monkeypatch, {"account": dict(ACCOUNT, id="11234567-89ab-4cde-8123-456789abcdef")})
    with pytest.raises(HTTPException):
        transport.account_request("status", account_id=ID)


@pytest.mark.parametrize("code", [302, 401, 400, 404, 409, 500, 503])
def test_http_errors(monkeypatch, code):
    opener, _ = mocked(monkeypatch, {})
    opener.open.side_effect = HTTPError(transport.SERVICE_URL, code, TOKEN, {}, None)
    with pytest.raises(HTTPException) as result:
        transport.account_request("connect", account_id=ID)
    assert result.value.status_code == (code if code in (400, 404, 409) else 503)
    assert TOKEN not in result.value.detail
    assert opener.open.call_count == 1


def test_uncertain_mutation_not_retried(monkeypatch):
    opener, _ = mocked(monkeypatch, {})
    opener.open.side_effect = URLError(TOKEN)
    with pytest.raises(HTTPException) as result:
        transport.account_request("create", label="Demo")
    assert "unverified" in result.value.detail
    assert TOKEN not in result.value.detail
    assert opener.open.call_count == 1


def test_oversized_response(monkeypatch):
    opener, _ = mocked(monkeypatch, {})
    response = io.BytesIO(b" " * (transport.MAX_RESPONSE_BYTES + 1))
    response.status = 200
    opener.open.return_value = response
    with pytest.raises(HTTPException):
        transport.account_request("list")


@pytest.mark.parametrize("payload", [
    {"qrAvailable": True, "qr": None},
    {"qrAvailable": False, "qr": "fictional-secret"},
    {"qrAvailable": 1, "qr": "fictional-secret"},
    {"qrAvailable": True, "qr": ""},
    {"qrAvailable": True, "qr": "x" * 4097},
    {"qrAvailable": True, "qr": "fictional-secret\n"},
    {"qrAvailable": True, "qr": 123},
    {"qrAvailable": False},
    {"qrAvailable": True, "qr": "fictional-secret", "private": "hidden"},
])
def test_invalid_qr_response(monkeypatch, payload):
    opener, _ = mocked(monkeypatch, payload)
    with pytest.raises(HTTPException) as result:
        transport.account_request("qr", account_id=ID)
    assert result.value.status_code == 503
    assert result.value.detail == "Account service unavailable."
    assert opener.open.call_count == 1


def test_qr_unavailable(monkeypatch):
    payload = {"qrAvailable": False, "qr": None}
    opener, _ = mocked(monkeypatch, payload)
    assert transport.account_request("qr", account_id=ID) == payload
    assert opener.open.call_count == 1


def test_qr_transport_error_does_not_leak_secret(monkeypatch):
    opener, _ = mocked(monkeypatch, {})
    opener.open.side_effect = URLError("fictional-secret")
    with pytest.raises(HTTPException) as result:
        transport.account_request("qr", account_id=ID)
    assert result.value.status_code == 503
    assert result.value.detail == "Account service unavailable."
    assert opener.open.call_count == 1


@pytest.mark.parametrize("payload", [
    {"id": ID, "qrAvailable": False, "image": None},
    {"id": ID, "qrAvailable": True, "image": PNG_FIXTURE},
])
def test_qr_image_valid(monkeypatch, payload):
    mocked(monkeypatch, payload)
    assert transport.account_request("qr-image", account_id=ID) == payload


@pytest.mark.parametrize("payload", [
    {"id": "11234567-89ab-4cde-8123-456789abcdef", "qrAvailable": True, "image": PNG_FIXTURE},
    {"id": ID, "qrAvailable": True, "image": None},
    {"id": ID, "qrAvailable": False, "image": PNG_FIXTURE},
    {"id": ID, "qrAvailable": True, "image": "https://example.invalid/qr.png"},
    {"id": ID, "qrAvailable": True, "image": "data:image/png;base64,iVBORw0KGgo="},
    {"id": ID, "qrAvailable": True, "image": PNG_FIXTURE + "!"},
    {"id": ID, "qrAvailable": True, "image": "x" * 262145},
    {"id": ID, "qrAvailable": True, "image": PNG_FIXTURE, "qr": "secret"},
])
def test_qr_image_invalid(monkeypatch, payload):
    opener, _ = mocked(monkeypatch, payload)
    with pytest.raises(HTTPException) as result:
        transport.account_request("qr-image", account_id=ID)
    assert result.value.status_code == 503
    assert result.value.detail == "Account service unavailable."
    assert opener.open.call_count == 1


@pytest.mark.parametrize("payload", [
    {"activeAccount": {"id": "11234567-89ab-4cde-8123-456789abcdef", "label": "Other"}},
    {"activeAccount": None},
    {"activeAccount": {"id": ID, "label": " "}},
    {"activeAccount": {"id": ID, "label": "Demo"}, "extra": True},
    {"account": ACCOUNT},
])
def test_invalid_selection_response(monkeypatch, payload):
    opener, _ = mocked(monkeypatch, payload)
    with pytest.raises(HTTPException) as result:
        transport.account_request("select", account_id=ID)
    assert result.value.status_code == 503
    assert "unverified" in result.value.detail
    assert opener.open.call_count == 1


@pytest.mark.parametrize("operation,timeout", [("groups", 20), ("groups/approve", 25), ("groups/revoke", 10)])
def test_group_transport(monkeypatch, operation, timeout):
    mutation = operation != "groups"
    payload = ({"id": ID, "groupId": "123@g.us", "approved": operation == "groups/approve"} if mutation else
               {"id": ID, "groups": [{"id": "123@g.us", "name": "Demo", "approved": True}], "approvedGroupIds": ["123@g.us", "456@g.us"]})
    opener, _ = mocked(monkeypatch, payload)
    kwargs = {"group_id": "123@g.us"} if mutation else {}
    assert transport.account_request(operation, account_id=ID, **kwargs) == payload
    request = opener.open.call_args.args[0]
    assert request.full_url == transport.SERVICE_URL + transport.ACCOUNT_PATH + f"/{ID}/{operation}"
    assert request.get_method() == ("POST" if mutation else "GET")
    assert request.get_header("X-whatsapp-token") == TOKEN
    assert (json.loads(request.data) if mutation else request.data) == ({"groupId": "123@g.us"} if mutation else None)
    assert opener.open.call_args.kwargs == {"timeout": timeout}
    assert opener.open.call_count == 1


@pytest.mark.parametrize("operation,payload", [
    ("groups", {"id": ID, "groups": [], "approvedGroupIds": ["123@g.us", "123@g.us"]}),
    ("groups", {"id": ID, "groups": [{"id": "123@g.us", "name": "Demo", "approved": True}], "approvedGroupIds": []}),
    ("groups", {"id": ID, "groups": [{"id": "123@g.us", "name": "Demo", "approved": False, "participants": []}], "approvedGroupIds": []}),
    ("groups", {"id": "other", "groups": [], "approvedGroupIds": []}),
    ("groups/approve", {"id": ID, "groupId": "456@g.us", "approved": True}),
    ("groups/approve", {"id": ID, "groupId": "123@g.us", "approved": False}),
    ("groups/revoke", {"id": ID, "groupId": "123@g.us", "approved": 0}),
])
def test_invalid_group_response(monkeypatch, operation, payload):
    opener, _ = mocked(monkeypatch, payload)
    kwargs = {} if operation == "groups" else {"group_id": "123@g.us"}
    with pytest.raises(HTTPException) as exc:
        transport.account_request(operation, account_id=ID, **kwargs)
    assert exc.value.status_code == 503
    assert opener.open.call_count == 1


@pytest.mark.parametrize("changes", [None, {"id": "wrong"}, {"groupId": "456@g.us"}, {"eligible": 1}, {"deliveryEnabled": True}, {"secret": "hidden"}])
def test_report_preflight_contract(monkeypatch, changes):
    payload = dict(id=ID, groupId="123@g.us", eligible=True, deliveryEnabled=False)
    payload.update(changes or {})
    opener, _ = mocked(monkeypatch, payload)
    if changes is None:
        assert transport.account_request("delivery/prepare", account_id=ID, group_id="123@g.us") == payload
        req = opener.open.call_args.args[0]
        assert req.full_url.endswith(f"/{ID}/delivery/prepare")
        assert req.get_method() == "POST" and json.loads(req.data) == {"groupId": "123@g.us"}
    else:
        with pytest.raises(HTTPException) as error:
            transport.account_request("delivery/prepare", account_id=ID, group_id="123@g.us")
        assert error.value.status_code == 503
    assert opener.open.call_count == 1


@pytest.mark.parametrize("value", [None, "false", "true", "TRUE", "", "1", " true "])
def test_v2_report_delivery_mode(monkeypatch, value):
    monkeypatch.setenv("INFINITE_LOCAL_REPORTING_ENABLED", "true")
    if value is not None:
        monkeypatch.setenv("WHATSAPP_V2_REPORT_DELIVERY_ENABLED", value)
    if value in (None, "false", "true"):
        assert transport.v2_report_delivery_requested() is (value == "true")
        assert transport._configuration() == TOKEN
    else:
        with pytest.raises(HTTPException) as exc:
            transport._configuration()
        assert exc.value.status_code == 403
    urllib.request.build_opener.assert_not_called()


@pytest.mark.parametrize("key,value", [
    ("WHATSAPP_V2_ACCOUNT_MODE", "false"),
    ("INFINITE_TRUSTED_WORKSTATION_MODE", "false"),
    ("INFINITE_RUNTIME_PROFILE", "isolated"),
    ("INFINITE_LOCAL_REPORTING_ENABLED", "false"),
    *[(key, "true") for key in transport.DELIVERY_FLAGS],
    *[(key, "FALSE") for key in transport.DELIVERY_FLAGS],
])
def test_v2_report_delivery_unsafe_opt_in(monkeypatch, key, value):
    monkeypatch.setenv("WHATSAPP_V2_REPORT_DELIVERY_ENABLED", "true")
    monkeypatch.setenv("INFINITE_LOCAL_REPORTING_ENABLED", "true")
    monkeypatch.setenv(key, value)
    with pytest.raises(HTTPException) as exc:
        transport._configuration()
    assert exc.value.status_code == 403
    urllib.request.build_opener.assert_not_called()
