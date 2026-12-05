"""Controlled import execution safety tests."""

import json

import pytest

from src import import_execution as execution

from src.import_execution import (
    execute_import,
    ImportExecutionError,
)

from src.import_confirmation import (
    persist_validation,
    confirm_import,
    ImportConfirmationError,
)

from src.processing_lock import (
    processing_lock,
    ProcessingLockError,
)

from src.import_storage import create_session

from test_api_imports import sales_bytes, returns_bytes


REPORT_DATE = "2026-11-26"


@pytest.fixture
def workspace(tmp_path, monkeypatch):

    storage = tmp_path / "imports"
    mapping = tmp_path / "mapping.json"
    lock = tmp_path / "batch.lock"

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

    monkeypatch.setattr(
        execution,
        "CONFIG_PATH",
        mapping,
    )

    monkeypatch.setenv(
        "INFINITE_IMPORT_EXECUTION_ENABLED",
        "true",
    )

    calls = []

    def fake_processor(**kwargs):

        calls.append(kwargs)

        assert kwargs["require_confirmation"] is True
        assert kwargs["keep_incoming"] is True
        assert lock.exists()

        return {
            "status": "COMPLETED",
            "batch_id": "synthetic-batch",
            "run_id": 1,
            "database_status": "LOADED",
            "sales_rows": 2,
            "returns_rows": 1,
            "reports": [{}, {}, {}],
            "report_status": "DEVELOPMENT ONLY",
        }

    monkeypatch.setattr(
        execution,
        "process_batch",
        fake_processor,
    )

    session = create_session(
        "sales.xlsx",
        sales_bytes(),
        "returns.xlsx",
        returns_bytes(),
        imports_dir=storage,
    )

    session_id = session["session_id"]

    record = persist_validation(
        session_id,
        REPORT_DATE,
        imports_dir=storage,
        mapping_path=mapping,
    )

    confirmation = confirm_import(
        session_id=session_id,
        validation_id=record["validation_id"],
        report_date=REPORT_DATE,
        confirmed=True,
        imports_dir=storage,
        mapping_path=mapping,
    )

    return {
        "arguments": {
            "session_id": session_id,
            "validation_id": record["validation_id"],
            "report_date": REPORT_DATE,
            "imports_dir": storage,
            "lock_path": lock,
        },
        "directory": storage / session_id,
        "mapping": mapping,
        "lock": lock,
        "calls": calls,
    }


def run(workspace, **changes):

    arguments = dict(workspace["arguments"])

    arguments.update(changes)

    return execute_import(**arguments)


def test_execution_disabled(workspace, monkeypatch):

    monkeypatch.setenv(
        "INFINITE_IMPORT_EXECUTION_ENABLED",
        "false",
    )

    with pytest.raises(ImportExecutionError):

        run(workspace)

    assert workspace["calls"] == []


def test_successful_execution(workspace):

    result = run(workspace)

    assert result["status"] == "COMPLETED"
    assert result["run_id"] == 1
    assert result["report_count"] == 3
    assert result["distribution_enabled"] is False

    assert len(workspace["calls"]) == 1

    assert not workspace["lock"].exists()


def test_execution_record_persisted(workspace):

    result = run(workspace)

    path = workspace["directory"] / "processing.json"

    stored = json.loads(
        path.read_text(encoding="utf-8")
    )

    assert stored == result


def test_duplicate_execution_rejected(workspace):

    run(workspace)

    with pytest.raises(ImportExecutionError):

        run(workspace)

    assert len(workspace["calls"]) == 1


def test_wrong_validation_id_rejected(workspace):

    with pytest.raises(ImportExecutionError):

        run(
            workspace,
            validation_id="0" * 32,
        )

    assert workspace["calls"] == []


def test_wrong_date_rejected(workspace):

    with pytest.raises(ImportExecutionError):

        run(
            workspace,
            report_date="2026-11-25",
        )

    assert workspace["calls"] == []


def test_missing_confirmation_rejected(workspace):

    path = workspace["directory"] / "confirmation.json"

    path.unlink()

    with pytest.raises(ImportConfirmationError):

        run(workspace)

    assert workspace["calls"] == []


def test_changed_mapping_rejected(workspace):

    path = workspace["mapping"]

    path.write_text(
        path.read_text(encoding="utf-8") + "\n",
        encoding="utf-8",
    )

    with pytest.raises(ImportConfirmationError):

        run(workspace)

    assert workspace["calls"] == []


def test_concurrent_batch_rejected(workspace):

    with processing_lock(workspace["lock"]):

        with pytest.raises(ProcessingLockError):

            run(workspace)

    assert workspace["calls"] == []


def test_failed_processing_recorded(workspace, monkeypatch):

    def fail(**kwargs):

        raise RuntimeError("Synthetic processing failure")

    monkeypatch.setattr(
        execution,
        "process_batch",
        fail,
    )

    with pytest.raises(RuntimeError):

        run(workspace)

    state = json.loads(
        (
            workspace["directory"] / "processing.json"
        ).read_text(encoding="utf-8")
    )

    assert state["status"] == "FAILED"
    assert state["distribution_enabled"] is False

    assert not workspace["lock"].exists()


def test_uploaded_files_preserved(workspace):

    directory = workspace["directory"]

    sales_before = (directory / "sales.xlsx").read_bytes()

    returns_before = (directory / "returns.xlsx").read_bytes()

    run(workspace)

    assert (directory / "sales.xlsx").read_bytes() == sales_before

    assert (directory / "returns.xlsx").read_bytes() == returns_before
