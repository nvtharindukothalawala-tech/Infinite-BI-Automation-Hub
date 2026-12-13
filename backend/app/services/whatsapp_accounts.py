"""Restricted internal transport for V2 account management (no delivery)."""

import base64
import binascii
import json
import os
import re
import urllib.request
from urllib.error import HTTPError, URLError

from fastapi import HTTPException


SERVICE_URL = "http://127.0.0.1:3100"
ACCOUNT_PATH = "/api/whatsapp/accounts"
UUID_PATTERN = re.compile(r"[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}")
DELIVERY_FLAGS = (
    "WHATSAPP_GATEWAY_ENABLED", "WHATSAPP_DEV_SEND_ENABLED",
    "WHATSAPP_REPORT_SEND_ENABLED", "WHATSAPP_DASHBOARD_TEST_SEND_ENABLED",
    "INFINITE_FINANCIAL_DISTRIBUTION_ENABLED",
)
OPERATIONS = {
    "list": ("GET", "", 5),
    "create": ("POST", "", 10),
    "status": ("GET", "/status", 5),
    "qr": ("GET", "/qr", 5),
    "qr-image": ("GET", "/qr-image", 5),
    "select": ("POST", "/select", 10),
    "delivery/prepare": ("POST", "/delivery/prepare", 25),
    "groups": ("GET", "/groups", 20),
    "groups/approve": ("POST", "/groups/approve", 25),
    "groups/revoke": ("POST", "/groups/revoke", 10),
    "connect": ("POST", "/connect", 195),
    "disconnect": ("POST", "/disconnect", 60),
    "reconnect": ("POST", "/reconnect", 255),
}
MAX_RESPONSE_BYTES = 1024 * 1024


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def v2_report_delivery_requested():
    """Configuration opt-in only; not a delivery authorization."""
    value = os.getenv("WHATSAPP_V2_REPORT_DELIVERY_ENABLED", "false")
    if value not in ("true", "false"):
        raise HTTPException(403, "Invalid V2 report delivery configuration.")
    if value == "false":
        return False
    if (os.getenv("WHATSAPP_V2_ACCOUNT_MODE") != "true"
            or os.getenv("INFINITE_TRUSTED_WORKSTATION_MODE") != "true"
            or os.getenv("INFINITE_RUNTIME_PROFILE", "local") != "local"
            or os.getenv("INFINITE_LOCAL_REPORTING_ENABLED") != "true"
            or any(os.getenv(key, "false") != "false" for key in DELIVERY_FLAGS)):
        raise HTTPException(403, "Unsafe V2 report delivery configuration.")
    return True


def _configuration():
    v2_report_delivery_requested()
    if (
        os.getenv("WHATSAPP_V2_ACCOUNT_MODE") != "true"
        or os.getenv("INFINITE_TRUSTED_WORKSTATION_MODE") != "true"
        or os.getenv("INFINITE_RUNTIME_PROFILE", "local") != "local"
        or any(os.getenv(key, "false") != "false" for key in DELIVERY_FLAGS)
    ):
        raise HTTPException(403, "V2 account management is disabled.")
    token = os.getenv("WHATSAPP_INTERNAL_API_TOKEN", "")
    if (len(token) < 32 or any(not 33 <= ord(c) <= 126 for c in token)
            or os.getenv("WHATSAPP_SERVICE_URL", SERVICE_URL) != SERVICE_URL):
        raise HTTPException(503, "Account service configuration unavailable.")
    return token


def _identity(value):
    return isinstance(value, str) and UUID_PATTERN.fullmatch(value) is not None


def _group_identity(value):
    return isinstance(value, str) and len(value) <= 100 and re.fullmatch(r"[0-9]+(?:-[0-9]+)?@g\.us", value) is not None


def _account(value, status=True):
    if not isinstance(value, dict) or not _identity(value.get("id")):
        raise ValueError("Invalid account identity")
    label = value.get("label")
    if not isinstance(label, str) or not label.strip() or len(label.encode("utf-16-le")) // 2 > 80:
        raise ValueError("Invalid label")
    result = {"id": value["id"], "label": label}
    if status:
        state = value.get("status")
        if state not in ("disconnected", "initializing", "qr_ready", "authenticated", "ready", "auth_failure", "error", "disconnecting"):
            raise ValueError("Invalid status")
        result["status"] = state
        for key in ("connected", "authenticated", "qrReady", "initializing"):
            if type(value.get(key)) is not bool:
                raise ValueError("Invalid status flag")
            result[key] = value[key]
        if result["connected"] != (state == "ready"):
            raise ValueError("Inconsistent connection state")
        if result["connected"] and not result["authenticated"]:
            raise ValueError("Inconsistent authentication state")
        if result["qrReady"] and (state != "qr_ready" or result["authenticated"]):
            raise ValueError("Inconsistent QR state")
    return result


def _response(data, operation, account_id, group_id=None):
    if not isinstance(data, dict):
        raise ValueError("Invalid response")
    if operation == "list":
        if not isinstance(data.get("accounts"), list) or "activeAccountId" not in data:
            raise ValueError("Invalid list")
        accounts = [_account(item) for item in data["accounts"]]
        ids = {item["id"] for item in accounts}
        active = data["activeAccountId"]
        if len(ids) != len(accounts) or (active is not None and (not _identity(active) or active not in ids)):
            raise ValueError("Invalid account selection")
        return {"accounts": accounts, "activeAccountId": active}
    if operation == "delivery/prepare":
        if (set(data) != {"id", "groupId", "eligible", "deliveryEnabled"}
                or data["id"] != account_id or data["groupId"] != group_id
                or data["eligible"] is not True or data["deliveryEnabled"] is not False):
            raise ValueError("Invalid delivery preparation response")
        return data
    if operation == "groups":
        if set(data) != {"id", "groups", "approvedGroupIds"} or data["id"] != account_id:
            raise ValueError("Invalid group response")
        groups, approved = data["groups"], data["approvedGroupIds"]
        if (not isinstance(groups, list) or len(groups) > 1000
                or not isinstance(approved, list) or len(approved) > 1000
                or not all(_group_identity(item) for item in approved)
                or len(set(approved)) != len(approved)):
            raise ValueError("Invalid group list")
        approved_set, seen = set(approved), set()
        for group in groups:
            if (not isinstance(group, dict) or set(group) != {"id", "name", "approved"}
                    or not _group_identity(group["id"]) or group["id"] in seen
                    or not isinstance(group["name"], str) or not group["name"].strip()
                    or len(group["name"].encode("utf-16-le")) // 2 > 256
                    or type(group["approved"]) is not bool
                    or group["approved"] != (group["id"] in approved_set)):
                raise ValueError("Invalid group record")
            seen.add(group["id"])
        return {"id": account_id, "groups": groups, "approvedGroupIds": approved}
    if operation in ("groups/approve", "groups/revoke"):
        if (set(data) != {"id", "groupId", "approved"} or data["id"] != account_id
                or data["groupId"] != group_id or type(data["approved"]) is not bool
                or data["approved"] != (operation == "groups/approve")):
            raise ValueError("Invalid group permission response")
        return {"id": account_id, "groupId": group_id, "approved": data["approved"]}
    if operation == "select":
        if set(data) != {"activeAccount"}:
            raise ValueError("Invalid selection response")
        selected = _account(data["activeAccount"], status=False)
        if selected["id"] != account_id:
            raise ValueError("Account identity mismatch")
        return {"activeAccount": selected}
    if operation == "qr-image":
        if set(data) != {"id", "qrAvailable", "image"} or data["id"] != account_id or type(data["qrAvailable"]) is not bool:
            raise ValueError("Invalid QR image response")
        image = data["image"]
        if data["qrAvailable"]:
            prefix = "data:image/png;base64,"
            if not isinstance(image, str) or len(image) > 262144 or not image.startswith(prefix):
                raise ValueError("Invalid QR image")
            encoded = image[len(prefix):]
            try:
                png = base64.b64decode(encoded, validate=True)
            except (ValueError, binascii.Error):
                raise ValueError("Invalid QR image") from None
            if base64.b64encode(png).decode("ascii") != encoded or not png.startswith(b"\x89PNG\r\n\x1a\n") or len(png) < 33 or png[8:16] != b"\x00\x00\x00\x0dIHDR" or not png.endswith(b"\x00\x00\x00\x00IEND\xaeB`\x82"):
                raise ValueError("Invalid QR PNG")
            width, height = int.from_bytes(png[16:20], "big"), int.from_bytes(png[20:24], "big")
            if not 1 <= width == height <= 2048:
                raise ValueError("Invalid QR dimensions")
        elif image is not None:
            raise ValueError("Inconsistent QR image response")
        return {"id": account_id, "qrAvailable": data["qrAvailable"], "image": image}
    if operation == "qr":
        # The QR is an authentication secret, not an account status object.
        # Accept only the existing internal service contract; never pass extra fields.
        if set(data) != {"qrAvailable", "qr"} or type(data["qrAvailable"]) is not bool:
            raise ValueError("Invalid QR response")
        qr = data["qr"]
        if data["qrAvailable"]:
            if not isinstance(qr, str) or not 1 <= len(qr) <= 4096 or any(not 33 <= ord(c) <= 126 for c in qr):
                raise ValueError("Invalid QR value")
        elif qr is not None:
            raise ValueError("Inconsistent QR response")
        return {"qrAvailable": data["qrAvailable"], "qr": qr}
    account = _account(data.get("account"), status=operation != "create")
    if account_id is not None and account["id"] != account_id:
        raise ValueError("Account identity mismatch")
    return {"account": account}


def account_request(operation: str, *, account_id: str | None = None, label: str | None = None, group_id: str | None = None):
    """Issue one allowlisted request; never retry an uncertain mutation."""
    token = _configuration()
    if operation not in OPERATIONS:
        raise HTTPException(400, "Invalid account operation.")
    method, suffix, timeout = OPERATIONS[operation]
    if operation in ("list", "create"):
        if account_id is not None:
            raise HTTPException(400, "Unexpected account ID.")
        path = ACCOUNT_PATH
    else:
        if not _identity(account_id):
            raise HTTPException(400, "Invalid account ID.")
        path = f"{ACCOUNT_PATH}/{account_id}{suffix}"
    group_mutation = operation in ("groups/approve", "groups/revoke", "delivery/prepare")
    if group_mutation:
        if not _group_identity(group_id) or label is not None:
            raise HTTPException(400, "Invalid group request.")
    elif group_id is not None:
        raise HTTPException(400, "Unexpected group ID.")
    body = None
    if operation == "create":
        try:
            valid = isinstance(label, str) and bool(label.strip()) and len(label.strip().encode("utf-16-le")) // 2 <= 80
        except UnicodeError:
            valid = False
        if not valid:
            raise HTTPException(400, "Invalid account label.")
        body = json.dumps({"label": label.strip()}).encode("utf-8")
    elif label is not None:
        raise HTTPException(400, "Unexpected account label.")
    elif group_mutation:
        body = json.dumps({"groupId": group_id}).encode("utf-8")
    elif method == "POST":
        body = b"{}"
    headers = {"Accept": "application/json", "X-WhatsApp-Token": token}
    if body is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(SERVICE_URL + path, data=body, headers=headers, method=method)
    failure = ("Account operation outcome unverified. Refresh account status before retrying."
               if method == "POST" else "Account service unavailable.")
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirectHandler())
        with opener.open(request, timeout=timeout) as response:
            if response.status != (201 if operation == "create" else 200):
                raise ValueError("Unexpected response status")
            raw = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise ValueError("Response too large")
            return _response(json.loads(raw.decode("utf-8")), operation, account_id, group_id)
    except HTTPError as error:
        code = error.code
        error.close()
        if code in (400, 404, 409) or (code == 403 and operation in ("groups/approve", "delivery/prepare")):
            raise HTTPException(code, "Account request rejected.") from None
        raise HTTPException(503, failure) from None
    except (URLError, OSError, ValueError, TypeError, RecursionError):
        raise HTTPException(503, failure) from None
