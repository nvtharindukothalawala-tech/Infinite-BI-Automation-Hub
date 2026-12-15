"""Controlled permission for approved financial report sharing."""

import os


def financial_distribution_enabled():
    return (
        os.getenv("INFINITE_FINANCIAL_REVIEW_ENABLED") == "true"
        and os.getenv("INFINITE_FINANCIAL_DISTRIBUTION_ENABLED") == "true"
    )


def financial_batch_distribution_allowed(manifest):

    return (
        financial_distribution_enabled()
        and manifest.get("status") == "COMPLETED"
        and manifest.get("financial_review_only") is False
        and manifest.get("financial_distribution_approved") is True
        and manifest.get("confirmation_required") is True
        and manifest.get("financial_basis")
        == "VAT_EXCLUSIVE_PROVISIONAL_BILL_POLICY"
    )


# V2 financial permission is independent of legacy distribution.
# This permission establishes financial eligibility only.
# It does not authorize an actual WhatsApp delivery.

_V2_FINANCIAL_LEGACY_FLAGS = (
    "WHATSAPP_GATEWAY_ENABLED",
    "WHATSAPP_DEV_SEND_ENABLED",
    "WHATSAPP_REPORT_SEND_ENABLED",
    "WHATSAPP_DASHBOARD_TEST_SEND_ENABLED",
    "INFINITE_FINANCIAL_DISTRIBUTION_ENABLED",
)


def v2_financial_distribution_enabled():
    return (
        os.getenv("INFINITE_V2_FINANCIAL_DISTRIBUTION_ENABLED", "false")
        == "true"
        and os.getenv("INFINITE_FINANCIAL_REVIEW_ENABLED") == "true"
        and os.getenv("WHATSAPP_V2_ACCOUNT_MODE") == "true"
        and os.getenv("INFINITE_TRUSTED_WORKSTATION_MODE") == "true"
        and os.getenv("INFINITE_LOCAL_REPORTING_ENABLED") == "true"
        and os.getenv("INFINITE_RUNTIME_PROFILE", "local") == "local"
        and os.getenv("WHATSAPP_V2_REPORT_DELIVERY_ENABLED", "false")
        in ("true", "false")
        and all(
            os.getenv(key, "false") == "false"
            for key in _V2_FINANCIAL_LEGACY_FLAGS
        )
    )


def v2_financial_batch_distribution_allowed(manifest):
    return (
        v2_financial_distribution_enabled()
        and isinstance(manifest, dict)
        and manifest.get("status") == "COMPLETED"
        and manifest.get("financial_review_only") is False
        and manifest.get("financial_distribution_approved") is True
        and manifest.get("confirmation_required") is True
        and manifest.get("financial_basis")
        == "VAT_EXCLUSIVE_PROVISIONAL_BILL_POLICY"
    )


def financial_generation_distribution_enabled():
    mode = os.getenv("WHATSAPP_V2_ACCOUNT_MODE", "false")

    if mode == "true":
        return v2_financial_distribution_enabled()

    if mode == "false":
        return financial_distribution_enabled()

    return False


def financial_generation_batch_distribution_allowed(manifest):
    mode = os.getenv("WHATSAPP_V2_ACCOUNT_MODE", "false")

    if mode == "true":
        return v2_financial_batch_distribution_allowed(manifest)

    if mode == "false":
        return financial_batch_distribution_allowed(manifest)

    return False
