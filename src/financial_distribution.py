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
