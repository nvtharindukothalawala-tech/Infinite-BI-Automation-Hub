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


@pytest.fixture
def preparation(setup, monkeypatch):
    from backend.app.services import whatsapp_accounts as transport
    from dataclasses import replace
    for flag in transport.DELIVERY_FLAGS:
        monkeypatch.setenv(flag, "false")
    monkeypatch.setenv("WHATSAPP_V2_ACCOUNT_MODE", "true")
    monkeypatch.setenv("INFINITE_RUNTIME_PROFILE", "local")
    monkeypatch.setenv("WHATSAPP_INTERNAL_API_TOKEN", "fictional-" + "a" * 32)
    monkeypatch.setenv("WHATSAPP_SERVICE_URL", transport.SERVICE_URL)
    monkeypatch.setenv("INFINITE_FINANCIAL_REVIEW_ENABLED", "false")
    config = replace(api.WhatsAppGatewayConfig.from_env(), db_path=setup[3] / "test.db")
    monkeypatch.setattr(api, "WhatsAppGatewayConfig", type("Config", (), {"from_env": staticmethod(lambda: config)}))
    calls = []
    def preflight(operation, **kwargs):
        calls.append((operation, kwargs))
        return {"eligible": True, "deliveryEnabled": False}
    monkeypatch.setattr(api, "account_request", preflight)
    return setup, config, calls


PREP_ID = "01234567-89ab-4cde-8123-456789abcdef"


def test_v2_report_preparation_never_sends_or_reserves(preparation):
    setup, config, calls = preparation
    result = api.prepare_account_report(PREP_ID, request())
    assert result == {"id": PREP_ID, "group_id": REPORT_ID, "batch_id": "fictional-batch", "preparation_status": "READY_FOR_REVIEW", "delivery_enabled": False, "actual_sent": False}
    assert calls == [("delivery/prepare", {"account_id": PREP_ID, "group_id": REPORT_ID})]
    assert not setup[0] and not config.db_path.exists()


@pytest.mark.parametrize("changes,code", [({"approved": False}, 403), ({"source_confirmed": False}, 403), ({"batch_id": "wrong"}, 409), ({"group_id": TEST_ID}, 403)])
def test_v2_report_preparation_rejects_before_preflight(preparation, changes, code):
    with pytest.raises(HTTPException) as error:
        api.prepare_account_report(PREP_ID, request(**changes))
    assert error.value.status_code == code
    assert not preparation[2] and not preparation[0][0]


def test_v2_report_preparation_duplicate_is_account_independent(preparation):
    from src.whatsapp_gateway import reserve_live_delivery
    setup, config, calls = preparation
    key = f"report-v1-{date.today().isoformat()}-run-123"
    assert reserve_live_delivery(config, key, REPORT_ID)[0] is True
    for account in (PREP_ID, "11234567-89ab-4cde-8123-456789abcdef"):
        assert api.prepare_account_report(account, request())["preparation_status"] == "REVIEW_REQUIRED"
    assert len(calls) == 2 and not setup[0]


@pytest.mark.parametrize("case", ["stale", "hash", "financial", "delivery_flag"])
def test_v2_preparation_rejects_unsafe_configuration_or_archive(preparation, monkeypatch, case):
    setup, config, calls = preparation
    if case == "stale":
        setup[1]["completed_at_utc"] = (api.utc_now() - timedelta(hours=48)).isoformat()
    elif case == "hash":
        monkeypatch.setattr(api, "get_report_file", lambda *args: {"batch_id": "fictional-batch", "content": PNG, "sha256": "0" * 64})
    elif case == "financial":
        setup[1]["financial_review_only"] = True
    else:
        monkeypatch.setenv("WHATSAPP_REPORT_SEND_ENABLED", "true")
    with pytest.raises(HTTPException) as error:
        api.prepare_account_report(PREP_ID, request())
    assert error.value.status_code == (409 if case in ("stale", "hash") else 403)
    assert not calls and not setup[0] and not config.db_path.exists()


def test_v2_preparation_denied_destination_never_sends(preparation, monkeypatch):
    def reject(*args, **kwargs):
        raise HTTPException(403, "Denied")
    monkeypatch.setattr(api, "account_request", reject)
    with pytest.raises(HTTPException) as error:
        api.prepare_account_report(PREP_ID, request())
    assert error.value.status_code == 403
    assert not preparation[0][0] and not preparation[1].db_path.exists()


def test_v2_send_disabled_by_default(preparation, monkeypatch):
    monkeypatch.setenv('WHATSAPP_V2_REPORT_DELIVERY_ENABLED', 'false')
    with pytest.raises(HTTPException) as error:
        api.send_account_report(PREP_ID, request())
    assert error.value.status_code == 403
    assert not preparation[1].db_path.exists() and not preparation[2]


def test_v2_send_claim_and_history(preparation, monkeypatch):
    from src.account_delivery_tickets import claim_ticket
    monkeypatch.setenv('WHATSAPP_V2_REPORT_DELIVERY_ENABLED', 'true')
    _, config, _ = preparation
    calls = []
    def send(**kwargs):
        calls.append(kwargs)
        claim = claim_ticket(config, account_id=kwargs['id'], group_id=kwargs['groupId'], ticket=kwargs['ticket'])
        assert claim and claim['png'] == PNG
        return dict(id=kwargs['id'], groupId=kwargs['groupId'], status='SENT', actualSent=True, messageId='fictional')
    monkeypatch.setattr(api, 'send_delivery_ticket', send)
    assert api.send_account_report(PREP_ID, request())['delivery_status'] == 'SENT'
    assert api.send_account_report(PREP_ID, request())['delivery_status'] == 'ALREADY_SENT'
    assert len(calls) == 1


def test_v2_claim_requires_internal_token(preparation, monkeypatch):
    monkeypatch.setenv('WHATSAPP_V2_REPORT_DELIVERY_ENABLED', 'true')
    with pytest.raises(HTTPException) as error:
        api.claim_account_delivery(PREP_ID, api.DeliveryClaimRequest(groupId=REPORT_ID, ticket='a'*64), '')
    assert error.value.status_code == 401
    assert not preparation[1].db_path.exists()


def enable_v2_financial_fixture(preparation, monkeypatch):
    setup, config, calls = preparation

    monkeypatch.setenv(
        "INFINITE_FINANCIAL_REVIEW_ENABLED", "true"
    )
    monkeypatch.setenv(
        "INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED", "true"
    )
    monkeypatch.setenv(
        "INFINITE_FINANCIAL_DISTRIBUTION_ENABLED", "false"
    )

    setup[1].update({
        "status": "COMPLETED",
        "financial_review_only": False,
        "financial_distribution_approved": True,
        "confirmation_required": True,
        "financial_basis":
            "VAT_EXCLUSIVE_PROVISIONAL_BILL_POLICY",
    })

    return setup, config, calls


def test_v2_approved_financial_report_preparation(
    preparation, monkeypatch
):
    setup, config, calls = enable_v2_financial_fixture(
        preparation, monkeypatch
    )

    monkeypatch.setenv(
        "WHATSAPP_V2_REPORT_DELIVERY_ENABLED", "false"
    )

    result = api.prepare_account_report(
        PREP_ID, request()
    )

    assert result["preparation_status"] == "READY_FOR_REVIEW"
    assert result["delivery_enabled"] is False
    assert result["actual_sent"] is False

    assert not setup[0]
    assert not config.db_path.exists()
    assert calls


def test_v2_approved_financial_simulated_delivery(
    preparation, monkeypatch
):
    from src.account_delivery_tickets import claim_ticket

    setup, config, _ = enable_v2_financial_fixture(
        preparation, monkeypatch
    )

    monkeypatch.setenv(
        "WHATSAPP_V2_REPORT_DELIVERY_ENABLED", "true"
    )

    calls = []

    def simulated_transport(**kwargs):
        calls.append(kwargs)

        claim = claim_ticket(
            config,
            account_id=kwargs["id"],
            group_id=kwargs["groupId"],
            ticket=kwargs["ticket"],
        )

        assert claim
        assert claim["png"] == PNG

        return {
            "id": kwargs["id"],
            "groupId": kwargs["groupId"],
            "status": "SENT",
            "actualSent": True,
            "messageId": "fictional-financial-receipt",
        }

    monkeypatch.setattr(
        api, "send_delivery_ticket", simulated_transport
    )

    first = api.send_account_report(
        PREP_ID, request()
    )

    assert first["delivery_status"] == "SENT"
    assert first["actual_sent"] is True

    second = api.send_account_report(
        PREP_ID, request()
    )

    assert second["delivery_status"] == "ALREADY_SENT"
    assert second["actual_sent"] is False

    assert len(calls) == 1
    assert not setup[0]


@pytest.mark.parametrize("key,value", [
    ("INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED", "false"),
    ("INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED", "invalid"),
    ("INFINITE_FINANCIAL_DISTRIBUTION_ENABLED", "true"),
    ("INFINITE_TRUSTED_WORKSTATION_MODE", "false"),
])
def test_v2_financial_permission_rejected_before_transport(
    preparation, monkeypatch, key, value
):
    setup, config, calls = enable_v2_financial_fixture(
        preparation, monkeypatch
    )

    monkeypatch.setenv(
        "WHATSAPP_V2_REPORT_DELIVERY_ENABLED", "true"
    )
    monkeypatch.setenv(key, value)

    def forbidden_transport(**kwargs):
        pytest.fail("Unauthorized transport invocation")

    monkeypatch.setattr(
        api, "send_delivery_ticket", forbidden_transport
    )

    with pytest.raises(HTTPException) as error:
        api.send_account_report(
            PREP_ID, request()
        )

    assert error.value.status_code == 403
    assert not calls
    assert not setup[0]
    assert not config.db_path.exists()


@pytest.mark.parametrize("key,value", [
    ("financial_review_only", True),
    ("financial_distribution_approved", False),
    ("confirmation_required", False),
    ("financial_basis", "INVALID"),
])
def test_v2_financial_manifest_rejected_before_transport(
    preparation, monkeypatch, key, value
):
    setup, config, calls = enable_v2_financial_fixture(
        preparation, monkeypatch
    )

    setup[1][key] = value

    monkeypatch.setenv(
        "WHATSAPP_V2_REPORT_DELIVERY_ENABLED", "true"
    )

    def forbidden_transport(**kwargs):
        pytest.fail("Unauthorized transport invocation")

    monkeypatch.setattr(
        api, "send_delivery_ticket", forbidden_transport
    )

    with pytest.raises(HTTPException) as error:
        api.send_account_report(
            PREP_ID, request()
        )

    assert error.value.status_code == 403
    assert not calls
    assert not setup[0]
    assert not config.db_path.exists()


def test_v2_financial_uncertain_delivery_no_retry(
    preparation, monkeypatch
):
    from src.account_delivery_tickets import claim_ticket

    _, config, _ = enable_v2_financial_fixture(
        preparation, monkeypatch
    )

    monkeypatch.setenv(
        "WHATSAPP_V2_REPORT_DELIVERY_ENABLED", "true"
    )

    calls = []

    def uncertain_transport(**kwargs):
        calls.append(kwargs)

        claim = claim_ticket(
            config,
            account_id=kwargs["id"],
            group_id=kwargs["groupId"],
            ticket=kwargs["ticket"],
        )

        assert claim
        raise RuntimeError("Simulated transport interruption")

    monkeypatch.setattr(
        api, "send_delivery_ticket", uncertain_transport
    )

    first = api.send_account_report(
        PREP_ID, request()
    )

    second = api.send_account_report(
        PREP_ID, request()
    )

    assert first["delivery_status"] == "REVIEW_REQUIRED"
    assert second["delivery_status"] == "REVIEW_REQUIRED"

    assert first["actual_sent"] is False
    assert second["actual_sent"] is False
    assert len(calls) == 1


def test_v2_financial_revoked_after_preparation(
    preparation, monkeypatch
):
    setup, config, calls = enable_v2_financial_fixture(
        preparation, monkeypatch
    )

    monkeypatch.setenv(
        "WHATSAPP_V2_REPORT_DELIVERY_ENABLED", "true"
    )

    prepared = api.prepare_account_report(
        PREP_ID, request()
    )

    assert prepared["preparation_status"] == "READY_FOR_REVIEW"
    assert prepared["actual_sent"] is False

    monkeypatch.setenv(
        "INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED",
        "false",
    )

    def forbidden_transport(**kwargs):
        pytest.fail("Revoked financial permission reached transport")

    monkeypatch.setattr(
        api, "send_delivery_ticket", forbidden_transport
    )

    calls.clear()

    with pytest.raises(HTTPException) as error:
        api.send_account_report(PREP_ID, request())

    assert error.value.status_code == 403
    assert not calls
    assert not setup[0]
    assert not config.db_path.exists()


def test_v2_financial_revoked_during_authorization(
    preparation, monkeypatch
):
    setup, config, _ = enable_v2_financial_fixture(
        preparation, monkeypatch
    )

    monkeypatch.setenv(
        "WHATSAPP_V2_REPORT_DELIVERY_ENABLED", "true"
    )

    original_dispatch = api.dispatch_verified_report

    authorization_calls = []
    transport_calls = []

    def wrapped_dispatch(*args, **kwargs):
        original_authorize = kwargs["authorize"]

        def revoked_authorize():
            authorization_calls.append(True)

            monkeypatch.setenv(
                "INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED",
                "false",
            )

            return original_authorize()

        kwargs["authorize"] = revoked_authorize

        return original_dispatch(*args, **kwargs)

    def forbidden_transport(**kwargs):
        transport_calls.append(True)
        pytest.fail("Revoked financial authorization reached transport")

    monkeypatch.setattr(
        api,
        "dispatch_verified_report",
        wrapped_dispatch,
    )

    monkeypatch.setattr(
        api,
        "send_delivery_ticket",
        forbidden_transport,
    )

    result = api.send_account_report(
        PREP_ID, request()
    )

    assert authorization_calls
    assert result["delivery_status"] == "REVIEW_REQUIRED"
    assert result["actual_sent"] is False
    assert not transport_calls
    assert not setup[0]
