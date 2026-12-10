"""Report delivery tests: no real WhatsApp calls or business data."""
from datetime import date, timedelta
from pathlib import Path
import hashlib

import pytest
from fastapi import HTTPException
from backend.app.routers import whatsapp as api

TEST_ID = "100000000000001@g.us"
REPORT_ID = "100000000000002@g.us"
PNG = b"\x89PNG\r\n\x1a\nfictional test bytes"


@pytest.fixture
def setup(monkeypatch, tmp_path):
    for flag in ("INFINITE_TRUSTED_WORKSTATION_MODE", "INFINITE_LOCAL_REPORTING_ENABLED",
                 "WHATSAPP_REPORT_SEND_ENABLED", "WHATSAPP_GATEWAY_ENABLED", "WHATSAPP_DEV_SEND_ENABLED"):
        monkeypatch.setenv(flag, "true")
    monkeypatch.setenv("WHATSAPP_ALLOWED_TEST_GROUPS", TEST_ID)
    monkeypatch.setenv("WHATSAPP_ALLOWED_REPORT_GROUPS", REPORT_ID + "," + TEST_ID)
    monkeypatch.setattr(api, "__file__", str(tmp_path / "backend/app/routers/whatsapp.py"))
    monkeypatch.setattr(api, "whatsapp_groups", lambda: {"groups": [
        {"id": TEST_ID, "name": "TEST"}, {"id": REPORT_ID, "name": "Approved internal group"}]})
    monkeypatch.setattr(api, "check_service_health", lambda config: {"service": {"status": "ready", "sendingEnabled": True}})
    completed = api.utc_now().isoformat()
    manifest = {"status": "COMPLETED", "completed_at_utc": completed}
    report = {"batch_id": "fictional-batch", "run_id": 123}
    monkeypatch.setattr(api, "get_report_context", lambda report_date: (None, manifest, report))
    monkeypatch.setattr(api, "get_report_file", lambda *args: {"batch_id": "fictional-batch", "content": PNG, "sha256": hashlib.sha256(PNG).hexdigest()})
    calls = []
    def dispatch(**kwargs):
        assert Path(kwargs["image_path"]).read_bytes() == PNG
        assert kwargs["generated_at_utc"] == completed
        assert kwargs["dry_run"] is False and kwargs["approved"] is True
        calls.append(kwargs)
        return {"status": "SENT", "actual_sent": True, "sent_now": True, "message_id": "mock-only"}
    monkeypatch.setattr(api, "dispatch_whatsapp_report", dispatch)
    return calls, manifest, report, tmp_path


def request(**changes):
    data = dict(report_date=date.today(), batch_id="fictional-batch", group_id=REPORT_ID,
                caption="Fictional internal report", approved=True, source_confirmed=True)
    data.update(changes)
    return api.ReportDeliveryRequest(**data)


def test_report_send_exact_archived_bytes(setup):
    calls, _, _, root = setup
    result = api.report_delivery(request())
    assert result["delivery_status"] == "SENT" and result["actual_sent"] is True
    assert len(calls) == 1
    assert calls[0]["group_id"] == REPORT_ID
    assert calls[0]["delivery_key"].endswith("-run-123")
    assert not list((root / "data/whatsapp-report-delivery").iterdir())


@pytest.mark.parametrize("changes", [{"group_id": TEST_ID}, {"group_id": "100000000000003@g.us"},
                                     {"approved": False}, {"source_confirmed": False}])
def test_report_rejected_without_authorization(setup, changes):
    with pytest.raises(HTTPException) as error:
        api.report_delivery(request(**changes))
    assert error.value.status_code == 403
    assert setup[0] == []


def test_report_disabled(setup, monkeypatch):
    monkeypatch.setenv("WHATSAPP_REPORT_SEND_ENABLED", "false")
    with pytest.raises(HTTPException) as error:
        api.report_delivery(request())
    assert error.value.status_code == 403
    assert setup[0] == []


def test_report_wrong_batch(setup):
    with pytest.raises(HTTPException) as error:
        api.report_delivery(request(batch_id="wrong-batch"))
    assert error.value.status_code == 409
    assert setup[0] == []


def test_report_stale(setup):
    setup[1]["completed_at_utc"] = (api.utc_now() - timedelta(hours=48)).isoformat()
    with pytest.raises(HTTPException) as error:
        api.report_delivery(request())
    assert error.value.status_code == 409
    assert setup[0] == []


def test_report_changed_hash(setup, monkeypatch):
    monkeypatch.setattr(api, "get_report_file", lambda *args: {"batch_id": "fictional-batch", "content": PNG, "sha256": "0" * 64})
    with pytest.raises(HTTPException) as error:
        api.report_delivery(request())
    assert error.value.status_code == 409
    assert setup[0] == []


def test_report_uncertain_does_not_retry(setup, monkeypatch):
    calls = []
    def dispatch(**kwargs):
        calls.append(kwargs)
        raise TimeoutError("mock timeout")
    monkeypatch.setattr(api, "dispatch_whatsapp_report", dispatch)
    result = api.report_delivery(request())
    assert result["delivery_status"] == "REVIEW_REQUIRED" and result["actual_sent"] is False
    assert len(calls) == 1


def test_report_duplicate_no_new_send(setup, monkeypatch):
    monkeypatch.setattr(api, "dispatch_whatsapp_report", lambda **kwargs: {"status": "DUPLICATE_SKIPPED"})
    monkeypatch.setattr(api, "get_dispatch_record", lambda *args: {"actual_sent": 1, "status": "SENT", "message_id": "mock-only"})
    result = api.report_delivery(request())
    assert result["delivery_status"] == "ALREADY_SENT"
    assert result["actual_sent"] is True


def enable_approved_financial_report(setup, monkeypatch):

    monkeypatch.setenv(
        "INFINITE_FINANCIAL_REVIEW_ENABLED", "true"
    )

    monkeypatch.setenv(
        "INFINITE_FINANCIAL_DISTRIBUTION_ENABLED", "true"
    )

    setup[1].update({
        "financial_review_only": False,
        "financial_distribution_approved": True,
        "confirmation_required": True,
        "financial_basis": "VAT_EXCLUSIVE_PROVISIONAL_BILL_POLICY",
    })


def test_approved_financial_report_delivery(setup, monkeypatch):

    enable_approved_financial_report(setup, monkeypatch)

    result = api.report_delivery(request())

    assert result["delivery_status"] == "SENT"
    assert result["actual_sent"] is True
    assert len(setup[0]) == 1


def test_old_financial_review_report_blocked(setup, monkeypatch):

    enable_approved_financial_report(setup, monkeypatch)

    setup[1]["financial_review_only"] = True

    with pytest.raises(HTTPException) as error:
        api.report_delivery(request())

    assert error.value.status_code == 403
    assert not setup[0]


def test_unapproved_financial_report_blocked(setup, monkeypatch):

    enable_approved_financial_report(setup, monkeypatch)

    setup[1]["financial_distribution_approved"] = False

    with pytest.raises(HTTPException) as error:
        api.report_delivery(request())

    assert error.value.status_code == 403
    assert not setup[0]


def test_financial_distribution_disabled(setup, monkeypatch):

    enable_approved_financial_report(setup, monkeypatch)

    monkeypatch.setenv(
        "INFINITE_FINANCIAL_DISTRIBUTION_ENABLED", "false"
    )

    with pytest.raises(HTTPException) as error:
        api.report_delivery(request())

    assert error.value.status_code == 403
    assert not setup[0]


def test_financial_report_without_confirmation_blocked(
    setup, monkeypatch
):

    enable_approved_financial_report(setup, monkeypatch)

    setup[1]["confirmation_required"] = False

    with pytest.raises(HTTPException) as error:
        api.report_delivery(request())

    assert error.value.status_code == 403
    assert not setup[0]
