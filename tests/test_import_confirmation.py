"""Persistent import confirmation tests."""

import json

from datetime import timedelta

import pytest

from src.import_storage import create_session

from src.import_confirmation import (
    persist_validation,
    confirm_import,
    ImportConfirmationError,
    session_lock,
    utc_now,
)

from test_api_imports import (
    sales_bytes,
    returns_bytes,
)


REPORT_DATE = "2026-11-26"


@pytest.fixture
def workspace(tmp_path):

    storage = tmp_path / "imports"

    mapping = tmp_path / "mapping.json"

    mapping.write_text(
        json.dumps({
            "schema_version": 1,
            "approval_status": "pending_business_review",
            "location_mapping": {
                "demo shop": "Demo Brand",
            },
            "blocked_locations": {},
            "reporting_entities": {
                "Demo Brand": {
                    "sector": "Fashion",
                    "segment": "Demo",
                },
            },
            "reporting_groups": {
                "GRAND TOTAL": ["Demo Brand"],
            },
        }),
        encoding="utf-8",
    )

    session = create_session(
        "sales.xlsx",
        sales_bytes(),
        "returns.xlsx",
        returns_bytes(),
        imports_dir=storage,
    )

    return {
        "session_id": session["session_id"],
        "imports_dir": storage,
        "mapping_path": mapping,
    }


def validate(workspace):

    return persist_validation(
        report_date=REPORT_DATE,
        **workspace,
    )


def confirm(workspace, record, **changes):

    arguments = {
        **workspace,
        "validation_id": record["validation_id"],
        "report_date": REPORT_DATE,
        "confirmed": True,
    }

    arguments.update(changes)

    return confirm_import(**arguments)


def directory(workspace):

    return (
        workspace["imports_dir"]
        / workspace["session_id"]
    )


def test_validation_persisted(workspace):

    result = validate(workspace)

    assert result["validation"]["status"] == "VALIDATED"

    assert (
        directory(workspace) / "validation.json"
    ).is_file()


def test_confirmation_saved(workspace):

    result = confirm(
        workspace,
        validate(workspace),
    )

    assert result["status"] == "CONFIRMED"

    assert result["distribution_enabled"] is False

    assert (
        directory(workspace) / "confirmation.json"
    ).is_file()


def test_explicit_confirmation_required(workspace):

    record = validate(workspace)

    with pytest.raises(ImportConfirmationError):

        confirm(
            workspace,
            record,
            confirmed=False,
        )


def test_changed_reporting_date_rejected(workspace):

    record = validate(workspace)

    with pytest.raises(ImportConfirmationError):

        confirm(
            workspace,
            record,
            report_date="2026-11-25",
        )


def test_old_validation_id_rejected(workspace):

    record = validate(workspace)

    with pytest.raises(ImportConfirmationError):

        confirm(
            workspace,
            record,
            validation_id="0" * 32,
        )


def test_mapping_change_rejected(workspace):

    record = validate(workspace)

    mapping = workspace["mapping_path"]

    mapping.write_text(
        mapping.read_text(encoding="utf-8") + "\n",
        encoding="utf-8",
    )

    with pytest.raises(ImportConfirmationError):

        confirm(workspace, record)


def test_revalidation_removes_confirmation(workspace):

    confirm(workspace, validate(workspace))

    validate(workspace)

    assert not (
        directory(workspace) / "confirmation.json"
    ).exists()


def test_expired_session_rejected(workspace):

    path = directory(workspace) / "session.json"

    metadata = json.loads(
        path.read_text(encoding="utf-8")
    )

    metadata["created_at_utc"] = (
        utc_now() - timedelta(hours=25)
    ).isoformat()

    path.write_text(
        json.dumps(metadata),
        encoding="utf-8",
    )

    with pytest.raises(ImportConfirmationError):

        validate(workspace)


def test_concurrent_session_lock(workspace):

    with session_lock(directory(workspace)):

        with pytest.raises(ImportConfirmationError):

            validate(workspace)


def test_processing_record_blocks_revalidation(workspace):

    path = directory(workspace) / "processing.json"

    path.write_text(
        json.dumps({"status": "PROCESSING"}),
        encoding="utf-8",
    )

    with pytest.raises(ImportConfirmationError):

        validate(workspace)
