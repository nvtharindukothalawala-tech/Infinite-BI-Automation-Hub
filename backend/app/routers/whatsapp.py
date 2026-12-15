
"""Read-only WhatsApp connection API for local development."""

import json
import urllib.request
from urllib.error import URLError

from fastapi import APIRouter, HTTPException

from src.whatsapp_gateway import WhatsAppGatewayConfig


router = APIRouter(
    prefix="/whatsapp",
    tags=["WhatsApp"],
)

SERVICE_URL = "http://127.0.0.1:3100"


def service_get(endpoint: str):
    # Never forward the internal token to a caller-controlled destination.
    if endpoint not in ("/api/whatsapp/status", "/api/whatsapp/groups"):
        raise HTTPException(
            status_code=503,
            detail="WhatsApp service unavailable.",
        )

    token = os.getenv("WHATSAPP_INTERNAL_API_TOKEN", "")
    if len(token) < 32 or any(not 33 <= ord(char) <= 126 for char in token):
        raise HTTPException(
            status_code=503,
            detail="WhatsApp service unavailable.",
        )

    class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None

    request = urllib.request.Request(
        url=f"{SERVICE_URL}{endpoint}",
        headers={
            "Accept": "application/json",
            "X-WhatsApp-Token": token,
        },
        method="GET",
    )

    try:
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            NoRedirectHandler(),
        )
        with opener.open(request, timeout=5) as response:
            return json.loads(response.read().decode("utf-8"))

    except (URLError, OSError, ValueError):
        raise HTTPException(
            status_code=503,
            detail="WhatsApp service unavailable.",
        ) from None

@router.get("/status")
def whatsapp_status():

    try:
        state = service_get("/api/whatsapp/status")

    except HTTPException:
        return {
            "reachable": False,
            "connected": False,
            "authenticated": False,
            "status": "unavailable",
            "sending_enabled": False,
            "distribution_enabled": False,
        }

    return {
        "reachable": True,
        "connected": (
            state.get("connected") is True
            and state.get("status") == "ready"
        ),
        "authenticated": (
            state.get("authenticated") is True
        ),
        "status": state.get("status", "unknown"),
        "sending_enabled": False,
        "distribution_enabled": False,
    }


@router.get("/groups")
def whatsapp_groups():

    config = WhatsAppGatewayConfig.from_env()

    state = service_get("/api/whatsapp/status")

    if (
        state.get("connected") is not True
        or state.get("status") != "ready"
    ):
        raise HTTPException(
            status_code=503,
            detail="WhatsApp is not ready.",
        )

    result = service_get("/api/whatsapp/groups")

    allowed = set(config.allowed_group_ids) | approved_report_groups()

    groups = [
        {
            "id": group["id"],
            "name": group["name"],
        }
        for group in result.get("groups", [])
        if group.get("allowlisted") is True
        and group.get("id") in allowed
    ]

    return {
        "success": True,
        "count": len(groups),
        "groups": groups,
        "distribution_enabled": False,
    }


# Controlled fictional report delivery endpoint.

import hashlib
import os

from pathlib import Path
from dataclasses import replace

from pydantic import BaseModel, Field, StrictBool

from src.whatsapp_gateway import (
    dispatch_whatsapp_report,
    check_service_health,
    utc_now,
)


class TestDeliveryRequest(BaseModel):
    group_id: str = Field(
        min_length=5,
        max_length=100,
    )

    approved: StrictBool

    dry_run: StrictBool = True

    caption: str = Field(
        min_length=1,
        max_length=500,
    )


@router.post("/test-delivery")
def test_delivery(payload: TestDeliveryRequest):

    if os.getenv(
        "INFINITE_TRUSTED_WORKSTATION_MODE"
    ) != "true":
        raise HTTPException(
            status_code=403,
            detail="Local test delivery is disabled.",
        )

    if payload.approved is not True:
        raise HTTPException(
            status_code=403,
            detail="Explicit approval is required.",
        )

    caption = payload.caption.strip()

    if not caption:
        raise HTTPException(
            status_code=400,
            detail="Caption is required.",
        )

    config = WhatsAppGatewayConfig.from_env()

    allowed_groups = whatsapp_groups()["groups"]

    if payload.group_id not in config.allowed_group_ids or payload.group_id not in {
        group["id"] for group in allowed_groups
    }:
        raise HTTPException(
            status_code=403,
            detail="Destination is not authorized.",
        )

    # Use only the dedicated fictional test image.
    # Never accept a file path from the browser.

    root = Path(__file__).resolve().parents[3]

    image = (
        root
        / "data"
        / "whatsapp-test-delivery"
        / "fictional-report.png"
    )

    if not image.is_file():
        raise HTTPException(
            status_code=404,
            detail="Fictional test PNG is missing.",
        )

    if image.resolve() != image:
        raise HTTPException(
            status_code=409,
            detail="Invalid test image location.",
        )

    content = image.read_bytes()

    if (
        len(content) <= 8
        or len(content) > 10 * 1024 * 1024
        or not content.startswith(
            bytes([137, 80, 78, 71, 13, 10, 26, 10])
        )
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid test PNG.",
        )

    # Stable server-generated key.
    # Caption changes cannot bypass duplicate protection.

    image_hash = hashlib.sha256(content).hexdigest()

    if image_hash != "0767d26132066c200b9c7c06058998f70d502b04e573efd6ae75105bb656a84b":
        raise HTTPException(
            status_code=409,
            detail="Approved fictional fixture has changed.",
        )

    delivery_key = (
        "fictional-dashboard-test-v1-" + image_hash
    )

    # Live delivery is intentionally disabled at this stage.

    if not payload.dry_run:
        if (
            os.getenv(
                "WHATSAPP_DASHBOARD_TEST_SEND_ENABLED"
            ) != "true"
            or not config.gateway_enabled
        ):
            raise HTTPException(
                status_code=403,
                detail="Live dashboard test delivery is disabled.",
            )

        if payload.group_id != "120363414428655832@g.us":
            raise HTTPException(
                status_code=403,
                detail="Only the TEST group is permitted.",
            )

        caption = "Fictional dashboard delivery test."

    config = replace(
        config,
        gateway_enabled=True,
        max_retries=0,
    )

    try:
        health = check_service_health(config)["service"]

        if (
            health.get("status") != "ready"
            or health.get("sendingEnabled") is not (not payload.dry_run)
        ):
            raise HTTPException(
                status_code=503,
                detail="Safe dry-run service is not ready.",
            )

        result = dispatch_whatsapp_report(
            delivery_key=delivery_key,
            group_id=payload.group_id,
            message="[TEST ONLY] " + caption,
            generated_at_utc=utc_now().isoformat(),
            config=config,
            image_path=str(image),
            dry_run=payload.dry_run,
            approved=True,
            approved_by="Local development operator",
        )

    except HTTPException:
        raise

    except Exception:
        raise HTTPException(
            status_code=503,
            detail="Test delivery preparation failed.",
        ) from None


    status = result.get("status")

    if payload.dry_run:
        if (
            status != "DRY_RUN"
            or result.get("actual_sent") is not False
            or result.get("service_accepted") is not True
        ):
            raise HTTPException(
                status_code=502,
                detail="Unexpected dry-run response.",
            )
    else:
        if status == "DUPLICATE_SKIPPED":
            status = (
                "ALREADY_SENT"
                if result.get("actual_sent") is True
                else "REVIEW_REQUIRED"
            )
        elif not (
            status == "SENT"
            and result.get("sent_now") is True
            and result.get("actual_sent") is True
            and result.get("message_id")
        ):
            status = "REVIEW_REQUIRED"

    return {
        "success": True,
        "test_only": True,
        "group_id": payload.group_id,
        "delivery_status": status,
        "actual_sent": status in ("SENT", "ALREADY_SENT"),
        "distribution_enabled": False,
        "result": result,
    }


@router.get("/history")
def whatsapp_history():
    """Return authorized local delivery history."""

    from src.whatsapp_gateway import get_delivery_history

    if (
        os.getenv("INFINITE_TRUSTED_WORKSTATION_MODE") != "true"
        or os.getenv("INFINITE_LOCAL_REPORTING_ENABLED") != "true"
    ):
        raise HTTPException(
            status_code=403,
            detail="Local delivery history is disabled.",
        )

    config = WhatsAppGatewayConfig.from_env()

    try:
        history = get_delivery_history(
            config=replace(config, allowed_group_ids=tuple(sorted(set(config.allowed_group_ids) | approved_report_groups()))),
            limit=50,
        )

    except Exception:
        raise HTTPException(
            status_code=503,
            detail="Delivery history is unavailable.",
        ) from None

    return {
        "success": True,
        "count": len(history),
        "history": history,
        "distribution_enabled": False,
    }


# User-initiated delivery of an integrity-checked archived PNG.
# This is not scheduled or unattended distribution.
from datetime import date
from tempfile import TemporaryDirectory
from pydantic import ConfigDict
from backend.app.services.reports import get_report_context, get_report_file
from src.whatsapp_gateway import validate_report_freshness, get_dispatch_record
from src.financial_distribution import (
    financial_distribution_enabled,
    financial_batch_distribution_allowed,
    v2_financial_batch_distribution_allowed,
)


def approved_report_groups():
    # Personal test destinations can never be report destinations.
    test_ids = set(WhatsAppGatewayConfig.from_env().allowed_group_ids)
    return {
        value.strip()
        for value in os.getenv("WHATSAPP_ALLOWED_REPORT_GROUPS", "").split(",")
        if value.strip().endswith("@g.us") and value.strip() not in test_ids
    }


class ReportDeliveryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    report_date: date
    batch_id: str = Field(min_length=1, max_length=160)
    group_id: str = Field(min_length=5, max_length=100)
    caption: str = Field(min_length=1, max_length=500)
    approved: StrictBool
    source_confirmed: StrictBool


@router.post("/report-delivery")
def report_delivery(payload: ReportDeliveryRequest):
    if (
        os.getenv("INFINITE_FINANCIAL_REVIEW_ENABLED") == "true"
        and not financial_distribution_enabled()
    ):
        raise HTTPException(403, "Financial review distribution is disabled.")
    if any(os.getenv(key) != "true" for key in (
        "INFINITE_TRUSTED_WORKSTATION_MODE",
        "INFINITE_LOCAL_REPORTING_ENABLED",
        "WHATSAPP_REPORT_SEND_ENABLED",
        "WHATSAPP_GATEWAY_ENABLED",
        "WHATSAPP_DEV_SEND_ENABLED",
    )):
        raise HTTPException(403, "Report delivery is disabled.")
    if payload.approved is not True or payload.source_confirmed is not True:
        raise HTTPException(403, "Source and recipient approval are required.")
    if not payload.caption.strip():
        raise HTTPException(400, "Caption is required.")

    allowed = approved_report_groups()
    if payload.group_id not in allowed:
        raise HTTPException(403, "Destination is not approved for business reports.")
    groups = whatsapp_groups()["groups"]
    group = next((g for g in groups if g["id"] == payload.group_id), None)
    if group is None or group["name"].strip().casefold() == "test":
        raise HTTPException(403, "Destination is unavailable or test-only.")

    config = replace(WhatsAppGatewayConfig.from_env(),
                     allowed_group_ids=tuple(sorted(allowed)),
                     max_retries=0, timeout_seconds=25.0)
    try:
        health = check_service_health(config)["service"]
        if health.get("status") != "ready" or health.get("sendingEnabled") is not True:
            raise HTTPException(503, "WhatsApp sending is not ready.")
        _, manifest, report = get_report_context(payload.report_date)
        if manifest.get("status") != "COMPLETED" or report["batch_id"] != payload.batch_id:
            raise HTTPException(409, "Report batch changed. Generate or open the latest report.")
        # Review reports must never enter the live delivery path, even after restart.
        if (
            "financial_review_only" in manifest
            or "financial_basis" in manifest
            or "financial_distribution_approved" in manifest
        ):
            if not financial_batch_distribution_allowed(manifest):
                raise HTTPException(
                    403,
                    "Financial report is not approved for distribution.",
                )
        elif os.getenv("INFINITE_FINANCIAL_REVIEW_ENABLED") == "true":
            raise HTTPException(
                403,
                "Selected report is not an approved financial report.",
            )
        # Use the archived completion timestamp, never the time of this send.
        completed = manifest["completed_at_utc"]
        validate_report_freshness(completed, config.max_report_age_hours)
        image = get_report_file(payload.report_date, "image", payload.batch_id)
        content = image["content"]
        digest = hashlib.sha256(content).hexdigest()
        if (image["batch_id"] != payload.batch_id or digest != image["sha256"]
            or len(content) <= 8 or len(content) > 10 * 1024 * 1024
            or not content.startswith(b"\x89PNG\r\n\x1a\n")):
            raise HTTPException(409, "Report PNG integrity verification failed.")
        # Do not alter the development watermark or claim source completeness.
        # Approval is the operator's explicit approval for internal evaluation.
        key = f"report-v1-{payload.report_date.isoformat()}-run-{report['run_id']}"
        root = Path(__file__).resolve().parents[3] / "data" / "whatsapp-report-delivery"
        root.mkdir(parents=True, exist_ok=True)
        if root.resolve() != root:
            raise HTTPException(409, "Invalid report delivery directory.")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(409, "Archived report is unavailable, stale, or invalid.") from None

    status = "REVIEW_REQUIRED"
    try:
        with TemporaryDirectory(prefix="report-", dir=root) as temporary:
            staged = Path(temporary) / (digest + ".png")
            staged.write_bytes(content)
            result = dispatch_whatsapp_report(
                delivery_key=key, group_id=payload.group_id,
                message=payload.caption.strip(), generated_at_utc=completed,
                config=config, image_path=str(staged), dry_run=False,
                approved=True, approved_by="Local operator: source and internal sharing confirmed",
            )
            if (result.get("status") == "SENT" and result.get("sent_now") is True
                and result.get("actual_sent") is True and result.get("message_id")):
                status = "SENT"
            elif result.get("status") == "DUPLICATE_SKIPPED":
                previous = get_dispatch_record(f"{key}:{payload.group_id}", config.db_path)
                if (previous and previous.get("actual_sent") == 1
                    and previous.get("status") == "SENT" and previous.get("message_id")):
                    status = "ALREADY_SENT"
    except Exception:
        # A timeout is not evidence that the message was not sent. Never retry.
        status = "REVIEW_REQUIRED"

    return {"success": True, "group_id": payload.group_id,
            "batch_id": payload.batch_id, "delivery_status": status,
            "actual_sent": status in ("SENT", "ALREADY_SENT")}


# V2 account management only. Existing delivery routes remain unchanged.
from backend.app.services.whatsapp_accounts import account_request


class AccountCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(min_length=1, max_length=80, strict=True)


class AccountOperationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


@router.get("/accounts")
def list_whatsapp_accounts():
    return account_request("list")


@router.post("/accounts", status_code=201)
def create_whatsapp_account(payload: AccountCreateRequest):
    return account_request("create", label=payload.label)


@router.get("/accounts/{id}/status")
def whatsapp_account_status(id: str):
    return account_request("status", account_id=id)


@router.get("/accounts/{id}/qr")
def whatsapp_account_qr(id: str):
    return account_request("qr", account_id=id)


@router.get("/accounts/{id}/qr-image")
def whatsapp_account_qr_image(id: str):
    return account_request("qr-image", account_id=id)


@router.post("/accounts/{id}/select")
def select_whatsapp_account(id: str, payload: AccountOperationRequest | None = None):
    return account_request("select", account_id=id)


@router.post("/accounts/{id}/connect")
def connect_whatsapp_account(id: str, payload: AccountOperationRequest | None = None):
    return account_request("connect", account_id=id)


@router.post("/accounts/{id}/disconnect")
def disconnect_whatsapp_account(id: str, payload: AccountOperationRequest | None = None):
    return account_request("disconnect", account_id=id)


@router.post("/accounts/{id}/reconnect")
def reconnect_whatsapp_account(id: str, payload: AccountOperationRequest | None = None):
    return account_request("reconnect", account_id=id)


class GroupPermissionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    groupId: str = Field(min_length=1, max_length=100, strict=True)


@router.get("/accounts/{id}/groups")
def whatsapp_account_groups(id: str):
    return account_request("groups", account_id=id)


@router.post("/accounts/{id}/groups/approve")
def approve_whatsapp_account_group(id: str, payload: GroupPermissionRequest):
    return account_request("groups/approve", account_id=id, group_id=payload.groupId)


@router.post("/accounts/{id}/groups/revoke")
def revoke_whatsapp_account_group(id: str, payload: GroupPermissionRequest):
    return account_request("groups/revoke", account_id=id, group_id=payload.groupId)


# V2 report preparation only: never stage, reserve, dispatch or enable delivery.
from src.whatsapp_gateway import inspect_report_duplicate
from backend.app.services.whatsapp_accounts import _configuration, _identity, _group_identity


def _verified_account_report(id: str, payload: ReportDeliveryRequest):
    _configuration()
    if os.getenv("INFINITE_LOCAL_REPORTING_ENABLED") != "true":
        raise HTTPException(403, "Local reporting is disabled.")
    if not _identity(id) or not _group_identity(payload.group_id) or not payload.caption.strip():
        raise HTTPException(400, "Invalid report preparation request.")
    if payload.approved is not True or payload.source_confirmed is not True:
        raise HTTPException(403, "Source and recipient approval are required.")
    config = WhatsAppGatewayConfig.from_env()
    if payload.group_id in config.allowed_group_ids:
        raise HTTPException(403, "Test destinations are not allowed.")
    try:
        _, manifest, report = get_report_context(payload.report_date)
        if manifest.get("status") != "COMPLETED" or report["batch_id"] != payload.batch_id:
            raise HTTPException(409, "Report batch changed.")
        if (any(key in manifest for key in ("financial_review_only", "financial_basis", "financial_distribution_approved"))
                or os.getenv("INFINITE_FINANCIAL_REVIEW_ENABLED") == "true"):
            if not v2_financial_batch_distribution_allowed(manifest):
                raise HTTPException(403, "Financial report is not approved for distribution.")
        validate_report_freshness(manifest["completed_at_utc"], config.max_report_age_hours)
        image = get_report_file(payload.report_date, "image", payload.batch_id)
        content = image["content"]
        if (image["batch_id"] != payload.batch_id or hashlib.sha256(content).hexdigest() != image["sha256"]
                or not 8 < len(content) <= 10 * 1024 * 1024 or not content.startswith(b"\x89PNG\r\n\x1a\n")):
            raise HTTPException(409, "Report PNG integrity verification failed.")
        key = f"report-v1-{payload.report_date.isoformat()}-run-{report['run_id']}"
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(409, "Archived report is unavailable, stale, or invalid.") from None
    account_request("delivery/prepare", account_id=id, group_id=payload.group_id)
    return config, key, content, image["sha256"]


@router.post("/accounts/{id}/report-prepare")
def prepare_account_report(id: str, payload: ReportDeliveryRequest):
    config, key, _, _ = _verified_account_report(id, payload)
    try:
        duplicate = inspect_report_duplicate(config, key, payload.group_id)
    except Exception:
        raise HTTPException(503, "Delivery history unavailable.") from None
    return {"id": id, "group_id": payload.group_id, "batch_id": payload.batch_id,
            "preparation_status": "READY_FOR_REVIEW" if duplicate == "CLEAR" else duplicate,
            "delivery_enabled": False, "actual_sent": False}


from fastapi import Header
from backend.app.services.account_delivery_bridge import (
    _enabled as _delivery_enabled, claim_delivery_payload, send_delivery_ticket,
)
from src.account_report_dispatch import dispatch_verified_report


class DeliveryClaimRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    groupId: str = Field(min_length=5, max_length=100, strict=True)
    ticket: str = Field(min_length=64, max_length=64, strict=True)


@router.post("/accounts/{id}/delivery-claim")
def claim_account_delivery(id: str, payload: DeliveryClaimRequest,
                           internal_token: str = Header(default="", alias="X-WhatsApp-Token")):
    return claim_delivery_payload(WhatsAppGatewayConfig.from_env(), id=id,
                                  groupId=payload.groupId, ticket=payload.ticket,
                                  internal_token=internal_token)


@router.post("/accounts/{id}/report-send")
def send_account_report(id: str, payload: ReportDeliveryRequest):
    _delivery_enabled()
    config, key, content, digest = _verified_account_report(id, payload)
    def authorize():
        _delivery_enabled()
        current_config, current_key, current_content, current_digest = _verified_account_report(id, payload)
        return (current_config.db_path == config.db_path and current_key == key
                and current_digest == digest and current_content == content)
    try:
        duplicate = inspect_report_duplicate(config, key, payload.group_id)
        status = duplicate if duplicate != "CLEAR" else dispatch_verified_report(
            config, account_id=id, group_id=payload.group_id, delivery_key=key,
            batch_id=payload.batch_id, caption=payload.caption, png=content, png_sha256=digest,
            approved=payload.approved, source_confirmed=payload.source_confirmed,
            authorize=authorize, transport=send_delivery_ticket)
    except Exception:
        status = "REVIEW_REQUIRED"
    return {"id": id, "group_id": payload.group_id, "batch_id": payload.batch_id,
            "delivery_status": status, "actual_sent": status == "SENT"}
