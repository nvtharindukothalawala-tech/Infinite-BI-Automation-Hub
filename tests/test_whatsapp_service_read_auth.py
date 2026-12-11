"""Mock-only tests for authenticated local WhatsApp read requests."""

import io
import urllib.request
from urllib.error import HTTPError
from unittest.mock import Mock

import pytest
from fastapi import HTTPException

from backend.app.routers.whatsapp import service_get


TOKEN = "test-token-" + "a" * 32


@pytest.mark.parametrize("endpoint", ["/api/whatsapp/status", "/api/whatsapp/groups"])
def test_read_requests_use_internal_token(monkeypatch, endpoint):
    monkeypatch.setenv("WHATSAPP_INTERNAL_API_TOKEN", TOKEN)
    opener = Mock()
    opener.open.return_value = io.BytesIO(b'{"success": true}')
    build = Mock(return_value=opener)
    monkeypatch.setattr(urllib.request, "build_opener", build)

    assert service_get(endpoint) == {"success": True}

    request = opener.open.call_args.args[0]
    headers = {key.lower(): value for key, value in request.header_items()}
    assert request.full_url == "http://127.0.0.1:3100" + endpoint
    assert request.get_method() == "GET"
    assert headers["x-whatsapp-token"] == TOKEN
    assert opener.open.call_args.kwargs == {"timeout": 5}

    proxy, redirect = build.call_args.args
    assert isinstance(proxy, urllib.request.ProxyHandler)
    assert proxy.proxies == {}
    assert isinstance(redirect, urllib.request.HTTPRedirectHandler)
    assert redirect.redirect_request(request, None, 302, "Found", {}, "https://example.invalid/") is None


@pytest.mark.parametrize("token", [None, "short", "a" * 32 + "\n"])
def test_invalid_token_fails_before_network(monkeypatch, token):
    if token is None:
        monkeypatch.delenv("WHATSAPP_INTERNAL_API_TOKEN", raising=False)
    else:
        monkeypatch.setenv("WHATSAPP_INTERNAL_API_TOKEN", token)
    build = Mock(side_effect=AssertionError("Network must not be used"))
    monkeypatch.setattr(urllib.request, "build_opener", build)

    with pytest.raises(HTTPException) as result:
        service_get("/api/whatsapp/status")

    assert result.value.status_code == 503
    build.assert_not_called()


@pytest.mark.parametrize("endpoint", ["/health", "//example.invalid/", "/api/whatsapp/groups?search=test"])
def test_unapproved_endpoint_fails_before_network(monkeypatch, endpoint):
    monkeypatch.setenv("WHATSAPP_INTERNAL_API_TOKEN", TOKEN)
    build = Mock(side_effect=AssertionError("Network must not be used"))
    monkeypatch.setattr(urllib.request, "build_opener", build)

    with pytest.raises(HTTPException) as result:
        service_get(endpoint)

    assert result.value.status_code == 503
    build.assert_not_called()


@pytest.mark.parametrize("status", [302, 401])
def test_http_failure_does_not_expose_token(monkeypatch, status):
    monkeypatch.setenv("WHATSAPP_INTERNAL_API_TOKEN", TOKEN)
    opener = Mock()
    opener.open.side_effect = HTTPError(
        "http://127.0.0.1:3100/api/whatsapp/status", status, TOKEN, {}, None
    )
    monkeypatch.setattr(urllib.request, "build_opener", Mock(return_value=opener))

    with pytest.raises(HTTPException) as result:
        service_get("/api/whatsapp/status")

    assert result.value.status_code == 503
    assert result.value.detail == "WhatsApp service unavailable."
    assert TOKEN not in str(result.value)
