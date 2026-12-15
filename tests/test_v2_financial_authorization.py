import os

from unittest.mock import patch

import pytest

from src.financial_distribution import (
    financial_distribution_enabled,
    financial_batch_distribution_allowed,
    financial_generation_distribution_enabled,
    financial_generation_batch_distribution_allowed,
    v2_financial_distribution_enabled,
    v2_financial_batch_distribution_allowed,
)


SAFE_V2 = {
    "WHATSAPP_V2_ACCOUNT_MODE": "true",
    "INFINITE_TRUSTED_WORKSTATION_MODE": "true",
    "INFINITE_LOCAL_REPORTING_ENABLED": "true",
    "INFINITE_RUNTIME_PROFILE": "local",
    "INFINITE_FINANCIAL_REVIEW_ENABLED": "true",
    "INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED": "true",
    "WHATSAPP_V2_REPORT_DELIVERY_ENABLED": "false",
    "INFINITE_FINANCIAL_DISTRIBUTION_ENABLED": "false",
    "WHATSAPP_GATEWAY_ENABLED": "false",
    "WHATSAPP_DEV_SEND_ENABLED": "false",
    "WHATSAPP_REPORT_SEND_ENABLED": "false",
    "WHATSAPP_DASHBOARD_TEST_SEND_ENABLED": "false",
}


VALID_MANIFEST = {
    "status": "COMPLETED",
    "financial_review_only": False,
    "financial_distribution_approved": True,
    "confirmation_required": True,
    "financial_basis": "VAT_EXCLUSIVE_PROVISIONAL_BILL_POLICY",
}


def test_default_permissions_disabled():
    with patch.dict(os.environ, {}, clear=True):
        assert not financial_distribution_enabled()
        assert not v2_financial_distribution_enabled()
        assert not financial_generation_distribution_enabled()


def test_v2_permission_without_legacy_permission():
    with patch.dict(os.environ, SAFE_V2, clear=True):
        assert v2_financial_distribution_enabled()
        assert financial_generation_distribution_enabled()
        assert not financial_distribution_enabled()


def test_generation_does_not_require_actual_delivery_opt_in():
    with patch.dict(os.environ, SAFE_V2, clear=True):
        assert v2_financial_batch_distribution_allowed(
            VALID_MANIFEST
        )
        assert os.environ[
            "WHATSAPP_V2_REPORT_DELIVERY_ENABLED"
        ] == "false"


def test_valid_delivery_opt_in_retains_financial_eligibility():
    env = {
        **SAFE_V2,
        "WHATSAPP_V2_REPORT_DELIVERY_ENABLED": "true",
    }

    with patch.dict(os.environ, env, clear=True):
        assert v2_financial_batch_distribution_allowed(
            VALID_MANIFEST
        )


@pytest.mark.parametrize("key,value", [
    ("INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED", "false"),
    ("INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED", "TRUE"),
    ("INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED", "1"),
    ("INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED", ""),
    ("INFINITE_FINANCIAL_REVIEW_ENABLED", "false"),
    ("WHATSAPP_V2_ACCOUNT_MODE", "false"),
    ("WHATSAPP_V2_ACCOUNT_MODE", "invalid"),
    ("INFINITE_TRUSTED_WORKSTATION_MODE", "false"),
    ("INFINITE_LOCAL_REPORTING_ENABLED", "false"),
    ("INFINITE_RUNTIME_PROFILE", "isolated"),
    ("INFINITE_FINANCIAL_DISTRIBUTION_ENABLED", "true"),
    ("WHATSAPP_GATEWAY_ENABLED", "true"),
    ("WHATSAPP_DEV_SEND_ENABLED", "true"),
    ("WHATSAPP_REPORT_SEND_ENABLED", "true"),
    ("WHATSAPP_DASHBOARD_TEST_SEND_ENABLED", "true"),
    ("WHATSAPP_GATEWAY_ENABLED", "invalid"),
    ("WHATSAPP_V2_REPORT_DELIVERY_ENABLED", "invalid"),
])
def test_unsafe_v2_configuration_rejected(key, value):
    with patch.dict(
        os.environ,
        {**SAFE_V2, key: value},
        clear=True,
    ):
        assert not v2_financial_distribution_enabled()
        assert not v2_financial_batch_distribution_allowed(
            VALID_MANIFEST
        )


def test_new_flag_missing():
    env = SAFE_V2.copy()
    del env["INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED"]

    with patch.dict(os.environ, env, clear=True):
        assert not v2_financial_distribution_enabled()


@pytest.mark.parametrize("key,value", [
    ("status", "FAILED"),
    ("financial_review_only", True),
    ("financial_review_only", 0),
    ("financial_distribution_approved", False),
    ("financial_distribution_approved", 1),
    ("confirmation_required", False),
    ("confirmation_required", 1),
    ("financial_basis", "INVALID"),
])
def test_invalid_financial_manifest_rejected(key, value):
    with patch.dict(os.environ, SAFE_V2, clear=True):
        assert not v2_financial_batch_distribution_allowed({
            **VALID_MANIFEST,
            key: value,
        })


@pytest.mark.parametrize("key", list(VALID_MANIFEST))
def test_missing_manifest_field_rejected(key):
    manifest = VALID_MANIFEST.copy()
    del manifest[key]

    with patch.dict(os.environ, SAFE_V2, clear=True):
        assert not v2_financial_batch_distribution_allowed(
            manifest
        )


@pytest.mark.parametrize("manifest", [
    None,
    [],
    "",
    42,
])
def test_invalid_manifest_type_rejected(manifest):
    with patch.dict(os.environ, SAFE_V2, clear=True):
        assert not v2_financial_batch_distribution_allowed(
            manifest
        )


def test_legacy_financial_policy_preserved():
    env = {
        "INFINITE_FINANCIAL_REVIEW_ENABLED": "true",
        "INFINITE_FINANCIAL_DISTRIBUTION_ENABLED": "true",
    }

    with patch.dict(os.environ, env, clear=True):
        assert financial_distribution_enabled()
        assert financial_generation_distribution_enabled()
        assert financial_batch_distribution_allowed(
            VALID_MANIFEST
        )
        assert financial_generation_batch_distribution_allowed(
            VALID_MANIFEST
        )
        assert not v2_financial_distribution_enabled()


def test_v2_new_flag_does_not_enable_legacy_distribution():
    with patch.dict(os.environ, SAFE_V2, clear=True):
        assert not financial_distribution_enabled()
        assert not financial_batch_distribution_allowed(
            VALID_MANIFEST
        )


def test_v2_does_not_fall_back_to_legacy_distribution():
    env = {
        **SAFE_V2,
        "INFINITE_FINANCIAL_DISTRIBUTION_ENABLED": "true",
        "INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED": "false",
    }

    with patch.dict(os.environ, env, clear=True):
        assert not financial_generation_distribution_enabled()
        assert not financial_generation_batch_distribution_allowed(
            VALID_MANIFEST
        )


def test_invalid_mode_fails_closed():
    env = {
        "WHATSAPP_V2_ACCOUNT_MODE": "invalid",
        "INFINITE_FINANCIAL_REVIEW_ENABLED": "true",
        "INFINITE_FINANCIAL_DISTRIBUTION_ENABLED": "true",
    }

    with patch.dict(os.environ, env, clear=True):
        assert not financial_generation_distribution_enabled()
        assert not financial_generation_batch_distribution_allowed(
            VALID_MANIFEST
        )


def test_valid_v2_generation_manifest():
    with patch.dict(os.environ, SAFE_V2, clear=True):
        assert financial_generation_batch_distribution_allowed(
            VALID_MANIFEST
        )
