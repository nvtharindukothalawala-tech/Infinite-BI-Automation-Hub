"""Controlled Python delivery interface for the local WhatsApp service."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
GATEWAY_LOG_DB = ROOT / "data" / "whatsapp_gateway_log.db"


class WhatsAppGatewayError(RuntimeError):
    """Raised when a delivery safety check or service call fails."""


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def parse_utc_timestamp(value: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise WhatsAppGatewayError("Report timestamp is required for freshness verification.")
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise WhatsAppGatewayError(f"Invalid ISO timestamp: {value}") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


@dataclass(frozen=True)
class WhatsAppGatewayConfig:
    base_url: str = "http://127.0.0.1:3100"
    gateway_enabled: bool = False
    allowed_group_ids: tuple[str, ...] = field(default_factory=tuple)
    timeout_seconds: float = 10.0
    max_retries: int = 2
    retry_backoff_seconds: float = 0.5
    max_report_age_hours: float = 24.0
    db_path: Path = GATEWAY_LOG_DB

    @classmethod
    def from_env(cls, db_path: Path = GATEWAY_LOG_DB) -> "WhatsAppGatewayConfig":
        enabled = os.getenv("WHATSAPP_GATEWAY_ENABLED", "false").strip().lower() == "true"
        raw_groups = os.getenv("WHATSAPP_ALLOWED_TEST_GROUPS", "")
        groups = tuple(
            gid.strip()
            for gid in raw_groups.split(",")
            if gid.strip().endswith("@g.us")
        )
        base_url = os.getenv("WHATSAPP_SERVICE_URL", "http://127.0.0.1:3100").strip().rstrip("/")
        return cls(
            base_url=base_url,
            gateway_enabled=enabled,
            allowed_group_ids=groups,
            db_path=db_path,
        )


def connect_log_db(db_path: Path = GATEWAY_LOG_DB) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def init_gateway_db(db_path: Path = GATEWAY_LOG_DB) -> None:
    conn = connect_log_db(db_path)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS whatsapp_dispatch_log (
                idempotency_key TEXT PRIMARY KEY,
                delivery_key TEXT NOT NULL,
                group_id TEXT NOT NULL,
                payload_sha256 TEXT NOT NULL,
                dry_run INTEGER NOT NULL,
                approved_by TEXT,
                service_accepted INTEGER NOT NULL DEFAULT 0,
                actual_sent INTEGER NOT NULL DEFAULT 0,
                message_id TEXT,
                status TEXT NOT NULL CHECK (
                    status IN (
                        'BLOCKED',
                        'DRY_RUN',
                        'DUPLICATE_SKIPPED',
                        'SENT',
                        'FAILED'
                    )
                ),
                error_message TEXT,
                attempt_count INTEGER NOT NULL DEFAULT 0,
                created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def compute_payload_sha256(group_id: str, message: str, image_path: str | None) -> str:
    hasher = hashlib.sha256()
    hasher.update(group_id.encode("utf-8"))
    hasher.update(b"\x00")
    hasher.update(message.encode("utf-8"))
    if image_path:
        img_file = Path(image_path).resolve()
        if not img_file.is_file():
            raise WhatsAppGatewayError(f"Report image not found: {img_file}")
        hasher.update(b"\x00")
        hasher.update(img_file.read_bytes())
    return hasher.hexdigest()


def validate_report_freshness(
    generated_at_utc: str,
    max_age_hours: float,
    now_utc: datetime | None = None,
) -> None:
    if max_age_hours <= 0:
        raise WhatsAppGatewayError("max_report_age_hours must be positive.")
    generated = parse_utc_timestamp(generated_at_utc)
    reference_now = now_utc or utc_now()
    if generated > reference_now + timedelta(minutes=5):
        raise WhatsAppGatewayError("Report timestamp is in the future.")
    age = reference_now - generated
    if age > timedelta(hours=max_age_hours):
        raise WhatsAppGatewayError(
            f"Stale report rejected: age {age} exceeds limit of {max_age_hours}h."
        )


def _http_json_request(
    url: str,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    timeout_seconds: float = 10.0,
) -> tuple[int, dict[str, Any]]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"

    # Authenticate delivery requests to the local Node.js service.
    authenticated_delivery = method.upper() == "POST"

    if authenticated_delivery:
        expected_url = (
            "http://127.0.0.1:3100/api/whatsapp/test-send"
        )

        if url != expected_url:
            raise WhatsAppGatewayError(
                "Untrusted WhatsApp delivery endpoint."
            )

        token = os.getenv(
            "WHATSAPP_INTERNAL_API_TOKEN", ""
        ).strip()

        if len(token) < 32:
            raise WhatsAppGatewayError(
                "Internal WhatsApp API token is unavailable."
            )

        headers["X-WhatsApp-Token"] = token

    req = urllib.request.Request(
        url=url,
        data=data,
        headers=headers,
        method=method,
    )

    class NoRedirectHandler(
        urllib.request.HTTPRedirectHandler
    ):
        def redirect_request(
            self, req, fp, code, msg,
            headers, newurl
        ):
            return None

    try:
        if authenticated_delivery:
            opener = urllib.request.build_opener(
                urllib.request.ProxyHandler({}),
                NoRedirectHandler(),
            )

            response = opener.open(
                req,
                timeout=timeout_seconds,
            )
        else:
            response = urllib.request.urlopen(
                req,
                timeout=timeout_seconds,
            )

        with response as resp:
            raw_body = resp.read().decode("utf-8")
            return resp.status, json.loads(raw_body) if raw_body else {}
    except urllib.error.HTTPError as exc:
        raw_body = exc.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(raw_body)
        except json.JSONDecodeError:
            parsed = {"message": raw_body or str(exc)}
        return exc.code, parsed
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise WhatsAppGatewayError(f"WhatsApp service unreachable: {exc}") from exc


def check_service_health(config: WhatsAppGatewayConfig) -> dict[str, Any]:
    last_error: Exception | None = None
    attempts = max(1, config.max_retries + 1)
    for attempt in range(1, attempts + 1):
        try:
            status_code, health = _http_json_request(
                f"{config.base_url}/health",
                method="GET",
                timeout_seconds=config.timeout_seconds,
            )
            if status_code == 200 and health.get("success") is True:
                return {
                    "reachable": True,
                    "attempts": attempt,
                    "service": health,
                }
            last_error = WhatsAppGatewayError(
                f"Unexpected health status {status_code}: {health}"
            )
        except WhatsAppGatewayError as exc:
            last_error = exc
        if attempt < attempts:
            time.sleep(config.retry_backoff_seconds * attempt)

    raise WhatsAppGatewayError(f"Health check failed after {attempts} attempts: {last_error}")


def _record_dispatch_log(
    db_path: Path,
    *,
    idempotency_key: str,
    delivery_key: str,
    group_id: str,
    payload_sha256: str,
    dry_run: bool,
    approved_by: str | None,
    service_accepted: bool,
    actual_sent: bool,
    message_id: str | None,
    status: str,
    error_message: str | None,
    attempt_count: int,
) -> None:
    init_gateway_db(db_path)
    now_iso = utc_now().isoformat()
    conn = connect_log_db(db_path)
    try:
        conn.execute(
            """
            INSERT INTO whatsapp_dispatch_log (
                idempotency_key,
                delivery_key,
                group_id,
                payload_sha256,
                dry_run,
                approved_by,
                service_accepted,
                actual_sent,
                message_id,
                status,
                error_message,
                attempt_count,
                created_at_utc,
                updated_at_utc
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(idempotency_key) DO UPDATE SET
                payload_sha256 = excluded.payload_sha256,
                dry_run = excluded.dry_run,
                approved_by = excluded.approved_by,
                service_accepted = excluded.service_accepted,
                actual_sent = excluded.actual_sent,
                message_id = excluded.message_id,
                status = excluded.status,
                error_message = excluded.error_message,
                attempt_count = excluded.attempt_count,
                updated_at_utc = excluded.updated_at_utc
                WHERE whatsapp_dispatch_log.actual_sent = 0
            """,
            (
                idempotency_key,
                delivery_key,
                group_id,
                payload_sha256,
                int(dry_run),
                approved_by,
                int(service_accepted),
                int(actual_sent),
                message_id,
                status,
                error_message,
                attempt_count,
                now_iso,
                now_iso,
            ),
        )
        conn.commit()
    finally:
        conn.close()


def get_dispatch_record(idempotency_key: str, db_path: Path = GATEWAY_LOG_DB) -> dict[str, Any] | None:
    init_gateway_db(db_path)
    conn = connect_log_db(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM whatsapp_dispatch_log WHERE idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def _dispatch_whatsapp_report_impl(
    *,
    delivery_key: str,
    group_id: str,
    message: str,
    generated_at_utc: str,
    config: WhatsAppGatewayConfig,
    image_path: str | None = None,
    dry_run: bool = True,
    approved: bool = False,
    approved_by: str | None = None,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Validate safety rules, prevent duplicates, and dispatch to local WhatsApp service."""
    clean_delivery_key = delivery_key.strip()
    clean_group_id = group_id.strip()
    clean_message = message.strip()
    clean_approver = approved_by.strip() if isinstance(approved_by, str) else ""

    if not clean_delivery_key:
        raise WhatsAppGatewayError("delivery_key is required.")
    if not clean_message:
        raise WhatsAppGatewayError("message must not be empty.")

    idempotency_key = f"{clean_delivery_key}:{clean_group_id}"
    payload_sha256 = compute_payload_sha256(clean_group_id, clean_message, image_path)

    # 1. Kill switch check
    if not config.gateway_enabled:
        reason = "Kill switch active: WHATSAPP_GATEWAY_ENABLED is false."
        _record_dispatch_log(
            config.db_path,
            idempotency_key=idempotency_key,
            delivery_key=clean_delivery_key,
            group_id=clean_group_id,
            payload_sha256=payload_sha256,
            dry_run=dry_run,
            approved_by=clean_approver or None,
            service_accepted=False,
            actual_sent=False,
            message_id=None,
            status="BLOCKED",
            error_message=reason,
            attempt_count=0,
        )
        return {
            "idempotency_key": idempotency_key,
            "status": "BLOCKED",
            "service_accepted": False,
            "actual_sent": False,
            "reason": reason,
        }

    # 2. Manual approval check
    if approved is not True or not clean_approver:
        reason = "Manual approval (approved=True and approved_by) is required."
        _record_dispatch_log(
            config.db_path,
            idempotency_key=idempotency_key,
            delivery_key=clean_delivery_key,
            group_id=clean_group_id,
            payload_sha256=payload_sha256,
            dry_run=dry_run,
            approved_by=clean_approver or None,
            service_accepted=False,
            actual_sent=False,
            message_id=None,
            status="BLOCKED",
            error_message=reason,
            attempt_count=0,
        )
        return {
            "idempotency_key": idempotency_key,
            "status": "BLOCKED",
            "service_accepted": False,
            "actual_sent": False,
            "reason": reason,
        }

    # 3. Allowlist recipient check
    if clean_group_id not in config.allowed_group_ids:
        reason = f"Recipient {clean_group_id} is not in allowed_group_ids."
        _record_dispatch_log(
            config.db_path,
            idempotency_key=idempotency_key,
            delivery_key=clean_delivery_key,
            group_id=clean_group_id,
            payload_sha256=payload_sha256,
            dry_run=dry_run,
            approved_by=clean_approver,
            service_accepted=False,
            actual_sent=False,
            message_id=None,
            status="BLOCKED",
            error_message=reason,
            attempt_count=0,
        )
        return {
            "idempotency_key": idempotency_key,
            "status": "BLOCKED",
            "service_accepted": False,
            "actual_sent": False,
            "reason": reason,
        }

    # 4. Stale-data check
    validate_report_freshness(
        generated_at_utc=generated_at_utc,
        max_age_hours=config.max_report_age_hours,
        now_utc=now_utc,
    )

    # 5. Idempotency check (never resend an already-sent live dispatch)
    existing = get_dispatch_record(idempotency_key, db_path=config.db_path)
    if existing and existing["actual_sent"] == 1 and not dry_run:
        return {
            "idempotency_key": idempotency_key,
            "status": "DUPLICATE_SKIPPED",
            "service_accepted": bool(existing["service_accepted"]),
            "actual_sent": True,
            "message_id": existing["message_id"],
            "reason": "Duplicate dispatch prevented; message was already sent.",
        }

    request_body: dict[str, Any] = {
        "groupId": clean_group_id,
        "message": clean_message,
        "dryRun": bool(dry_run),
    }
    if image_path:
        request_body["imagePath"] = str(Path(image_path).resolve())

    # Safe retries: only retry dry-run requests; live sends execute at most once to avoid duplicates.
    max_attempts = (config.max_retries + 1) if dry_run else 1
    last_error_msg = "Unknown dispatch error."

    for attempt in range(1, max_attempts + 1):
        try:
            status_code, body = _http_json_request(
                f"{config.base_url}/api/whatsapp/test-send",
                method="POST",
                payload=request_body,
                timeout_seconds=config.timeout_seconds,
            )
            service_accepted = status_code == 200 and body.get("accepted") is True
            actual_sent = status_code == 200 and body.get("sent") is True
            message_id = body.get("messageId")

            if status_code == 200 and body.get("success") is True:
                final_status = "DRY_RUN" if dry_run else ("SENT" if actual_sent else "FAILED")
                _record_dispatch_log(
                    config.db_path,
                    idempotency_key=idempotency_key,
                    delivery_key=clean_delivery_key,
                    group_id=clean_group_id,
                    payload_sha256=payload_sha256,
                    dry_run=dry_run,
                    approved_by=clean_approver,
                    service_accepted=service_accepted,
                    actual_sent=actual_sent,
                    message_id=message_id,
                    status=final_status,
                    error_message=None,
                    attempt_count=attempt,
                )
                return {
                    "idempotency_key": idempotency_key,
                    "status": final_status,
                    "service_accepted": service_accepted,
                    "actual_sent": actual_sent,
                    "message_id": message_id,
                    "attempts": attempt,
                }

            last_error_msg = f"HTTP {status_code}: {body.get('message', body)}"
        except WhatsAppGatewayError as exc:
            last_error_msg = str(exc)

        if attempt < max_attempts:
            time.sleep(config.retry_backoff_seconds * attempt)

    _record_dispatch_log(
        config.db_path,
        idempotency_key=idempotency_key,
        delivery_key=clean_delivery_key,
        group_id=clean_group_id,
        payload_sha256=payload_sha256,
        dry_run=dry_run,
        approved_by=clean_approver,
        service_accepted=False,
        actual_sent=False,
        message_id=None,
        status="FAILED",
        error_message=last_error_msg,
        attempt_count=max_attempts,
    )
    raise WhatsAppGatewayError(last_error_msg)



def reserve_live_delivery(config, delivery_key, group_id):
    init_gateway_db(config.db_path)

    conn = connect_log_db(config.db_path)

    key = f"{delivery_key.strip()}:{group_id.strip()}"

    try:
        conn.execute("BEGIN IMMEDIATE")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS whatsapp_live_reservations (
                idempotency_key TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL
            )
        """)

        existing = conn.execute(
            """
            SELECT actual_sent
            FROM whatsapp_dispatch_log
            WHERE idempotency_key = ?
            """,
            (key,),
        ).fetchone()

        if existing and existing["actual_sent"] == 1:
            conn.commit()
            return False, "ALREADY_SENT"

        reservation = conn.execute(
            """
            SELECT status
            FROM whatsapp_live_reservations
            WHERE idempotency_key = ?
            """,
            (key,),
        ).fetchone()

        if reservation:
            conn.commit()
            return False, reservation["status"]

        now = utc_now().isoformat()

        conn.execute(
            """
            INSERT INTO whatsapp_live_reservations
            VALUES (?, ?, ?, ?)
            """,
            (key, "IN_PROGRESS", now, now),
        )

        conn.commit()

        return True, "IN_PROGRESS"

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


def finalize_live_reservation(config, key, status):
    conn = connect_log_db(config.db_path)

    try:
        conn.execute(
            """
            UPDATE whatsapp_live_reservations
            SET status = ?, updated_at_utc = ?
            WHERE idempotency_key = ?
            """,
            (status, utc_now().isoformat(), key),
        )

        conn.commit()

    finally:
        conn.close()


def dispatch_whatsapp_report(
    *,
    delivery_key,
    group_id,
    message,
    generated_at_utc,
    config,
    image_path=None,
    dry_run=True,
    approved=False,
    approved_by=None,
    now_utc=None,
):
    if not isinstance(dry_run, bool):
        raise WhatsAppGatewayError(
            "dry_run must be an explicit boolean."
        )

    arguments = dict(
        delivery_key=delivery_key,
        group_id=group_id,
        message=message,
        generated_at_utc=generated_at_utc,
        config=config,
        image_path=image_path,
        dry_run=dry_run,
        approved=approved,
        approved_by=approved_by,
        now_utc=now_utc,
    )

    # Dry runs cannot reserve or send live messages.
    if dry_run:
        return _dispatch_whatsapp_report_impl(**arguments)

    # Validate before reserving a live delivery.
    if not config.gateway_enabled:
        raise WhatsAppGatewayError(
            "WhatsApp gateway is disabled."
        )

    if approved is not True or not (
        isinstance(approved_by, str) and approved_by.strip()
    ):
        raise WhatsAppGatewayError(
            "Explicit delivery approval is required."
        )

    if group_id.strip() not in config.allowed_group_ids:
        raise WhatsAppGatewayError(
            "Destination is not authorized."
        )

    if not delivery_key.strip() or not message.strip():
        raise WhatsAppGatewayError(
            "Delivery key and caption are required."
        )

    validate_report_freshness(
        generated_at_utc,
        config.max_report_age_hours,
        now_utc,
    )

    compute_payload_sha256(
        group_id.strip(),
        message.strip(),
        image_path,
    )

    key = f"{delivery_key.strip()}:{group_id.strip()}"

    reserved, previous_status = reserve_live_delivery(
        config,
        delivery_key,
        group_id,
    )

    if not reserved:
        return {
            "idempotency_key": key,
            "status": "DUPLICATE_SKIPPED",
            "service_accepted": False,
            "actual_sent": previous_status in (
                "SENT", "ALREADY_SENT"
            ),
            "sent_now": False,
            "previous_status": previous_status,
            "reason": "Existing delivery reservation; no resend.",
        }

    try:
        result = _dispatch_whatsapp_report_impl(**arguments)

        confirmed = (
            result.get("status") == "SENT"
            and result.get("actual_sent") is True
            and bool(result.get("message_id"))
        )

        finalize_live_reservation(
            config,
            key,
            "SENT" if confirmed else "REVIEW_REQUIRED",
        )

        result["sent_now"] = confirmed

        return result

    except Exception:
        finalize_live_reservation(
            config,
            key,
            "REVIEW_REQUIRED",
        )

        raise




def get_delivery_history(
    config: WhatsAppGatewayConfig,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Read authorized delivery records without modifying SQLite."""

    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("History limit must be between 1 and 100.")

    allowed = tuple(set(config.allowed_group_ids))

    if not allowed:
        return []

    path = Path(config.db_path).resolve()

    if not path.is_file():
        return []

    conn = sqlite3.connect(
        path.as_uri() + "?mode=ro",
        uri=True,
        timeout=5,
    )

    conn.row_factory = sqlite3.Row

    try:
        conn.execute("PRAGMA query_only = ON")
        conn.execute("BEGIN")

        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type = 'table'"
            )
        }

        if "whatsapp_dispatch_log" not in tables:
            return []

        placeholders = ",".join("?" for _ in allowed)

        rows = conn.execute(
            f"""
            SELECT idempotency_key,
                   group_id,
                   status,
                   dry_run,
                   actual_sent,
                   message_id,
                   attempt_count,
                   updated_at_utc
            FROM whatsapp_dispatch_log
            WHERE group_id IN ({placeholders})
            """,
            allowed,
        ).fetchall()

        records = {
            row["idempotency_key"]: dict(row)
            for row in rows
        }

        reservations = {}

        if "whatsapp_live_reservations" in tables:
            for row in conn.execute(
                """
                SELECT idempotency_key,
                       status,
                       updated_at_utc
                FROM whatsapp_live_reservations
                """
            ):
                key = row["idempotency_key"]
                group_id = key.rsplit(":", 1)[-1]

                if group_id in allowed:
                    reservations[key] = dict(row)

        history = []

        for key in records.keys() | reservations.keys():
            record = records.get(key)
            reservation = reservations.get(key)

            group_id = (
                record["group_id"]
                if record
                else key.rsplit(":", 1)[-1]
            )

            status = record["status"] if record else "REVIEW_REQUIRED"

            actual_sent = bool(
                record
                and record["actual_sent"] == 1
                and record["message_id"]
                and record["dry_run"] == 0
                and record["status"] == "SENT"
            )

            dry_run = bool(record and record["dry_run"])

            updated = record["updated_at_utc"] if record else ""

            if reservation:
                dry_run = False
                reservation_status = reservation["status"]

                updated = max(
                    updated,
                    reservation["updated_at_utc"],
                )

                if reservation_status == "SENT" and actual_sent:
                    status = "SENT"

                elif reservation_status == "IN_PROGRESS":
                    status = "IN_PROGRESS"
                    actual_sent = False

                else:
                    status = "REVIEW_REQUIRED"
                    actual_sent = False

            elif status == "SENT" and not actual_sent:
                status = "REVIEW_REQUIRED"

            history.append({
                "history_id": hashlib.sha256(
                    key.encode("utf-8")
                ).hexdigest(),
                "destination_label": (
                    "Report group (…" + group_id.split("@", 1)[0][-4:] + ")"
                    if key.startswith("report-v1-")
                    else "TEST" if len(allowed) == 1
                    else "Authorized test group"
                ),
                "status": status,
                "dry_run": dry_run,
                "actual_sent": actual_sent,
                "attempt_count": (
                    record["attempt_count"] if record else 0
                ),
                "updated_at_utc": updated,
            })

        history.sort(
            key=lambda item: (
                item["updated_at_utc"],
                item["history_id"],
            ),
            reverse=True,
        )

        return history[:limit]

    finally:
        conn.close()


def inspect_report_duplicate(config, delivery_key, group_id):
    """Read existing report/group records; no reservation or database creation."""
    key = f"{delivery_key.strip()}:{group_id.strip()}"
    path = Path(config.db_path).resolve()
    if not path.exists():
        return "CLEAR"
    conn = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5)
    try:
        conn.execute("PRAGMA query_only = ON")
        conn.execute("BEGIN")
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if "whatsapp_dispatch_log" in tables:
            row = conn.execute("SELECT actual_sent, status, message_id, dry_run FROM whatsapp_dispatch_log WHERE idempotency_key = ?", (key,)).fetchone()
            if row and row[0] == 1:
                return "ALREADY_SENT" if row[1] == "SENT" and row[2] and row[3] == 0 else "REVIEW_REQUIRED"
            if row and row[3] == 0:
                return "REVIEW_REQUIRED"
        if "whatsapp_live_reservations" in tables:
            row = conn.execute("SELECT status FROM whatsapp_live_reservations WHERE idempotency_key = ?", (key,)).fetchone()
            if row:
                return "REVIEW_REQUIRED"
        return "CLEAR"
    finally:
        conn.close()

def main() -> None:
    parser = argparse.ArgumentParser(description="Controlled WhatsApp gateway CLI (dev/test).")
    parser.add_argument("--health", action="store_true", help="Check local WhatsApp service health.")
    parser.add_argument("--dry-run-demo", action="store_true", help="Run a fictional dry-run dispatch check.")
    args = parser.parse_args()

    if not args.health and not args.dry_run_demo:
        parser.print_help()
        return

    config = WhatsAppGatewayConfig.from_env()
    if args.health:
        print(json.dumps(check_service_health(config), indent=2))
        return

    if args.dry_run_demo:
        if not config.allowed_group_ids:
            raise SystemExit("Set WHATSAPP_ALLOWED_TEST_GROUPS before running --dry-run-demo.")
        result = dispatch_whatsapp_report(
            delivery_key="dev-demo-001",
            group_id=config.allowed_group_ids[0],
            message="[DEV DRY-RUN] Fictional Daily Update Preview via Python Gateway",
            generated_at_utc=utc_now().isoformat(),
            config=config,
            dry_run=True,
            approved=True,
            approved_by="Tharindu (Dev Test)",
        )
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()