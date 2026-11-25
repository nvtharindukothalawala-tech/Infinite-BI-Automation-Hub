"""Scheduler safety and failure recovery tests."""

import json
import sqlite3

from pathlib import Path

import pytest

from openpyxl import Workbook

from src.ingestion import (
    SALES_COLUMNS,
    RETURNS_COLUMNS,
)

from src.batch_ready import (
    confirm_batch,
    validate_confirmation,
    BatchReadyError,
    READY_FILENAME,
)

from src.dump_detector import (
    scan_incoming,
    select_dump_pair,
)

from src.scheduler import (
    check_readiness,
    files_are_old_enough,
)

from src.database import file_hash

import src.batch_processor as processor


REPORT_DATE = "2026-11-25"


def create_workbook(path, headers):

    wb = Workbook()

    ws = wb.active
    ws.title = "Report"

    ws.append(list(headers))

    wb.save(path)
    wb.close()

    return path


@pytest.fixture
def batch(tmp_path):

    incoming = tmp_path / "incoming"
    incoming.mkdir()

    sales = create_workbook(
        incoming / "sales.xlsx",
        SALES_COLUMNS,
    )

    returns = create_workbook(
        incoming / "returns.xlsx",
        RETURNS_COLUMNS,
    )

    return incoming, sales, returns


def test_empty_folder(tmp_path):

    status, pair = check_readiness(
        incoming_dir=tmp_path,
        lock_path=tmp_path / "batch.lock",
    )

    assert status == "EMPTY"
    assert pair is None


def test_existing_lock(tmp_path):

    lock = tmp_path / "batch.lock"

    lock.write_text(
        "12345",
        encoding="utf-8",
    )

    status, pair = check_readiness(
        incoming_dir=tmp_path,
        lock_path=lock,
    )

    assert status == "LOCKED"
    assert pair is None


def test_incomplete_batch(tmp_path):

    create_workbook(
        tmp_path / "sales.xlsx",
        SALES_COLUMNS,
    )

    status, pair = check_readiness(
        incoming_dir=tmp_path,
        lock_path=tmp_path / "batch.lock",
    )

    assert status == "WAITING_FOR_PAIR"
    assert pair is None


def test_recent_files_wait(batch):

    incoming, sales, returns = batch

    assert not files_are_old_enough(
        (sales, returns),
        minimum_age=3600,
    )


def test_confirmed_batch(batch):

    incoming, sales, returns = batch

    confirm_batch(
        directory=incoming,
        report_date=REPORT_DATE,
    )

    result = validate_confirmation(
        incoming,
        (sales, returns),
        REPORT_DATE,
    )

    assert result["confirmation_type"] == (
        "USER_CONFIRMED"
    )

    assert result["files"]["sales"]["sha256"] == (
        file_hash(sales)
    )


def test_missing_confirmation(batch):

    incoming, sales, returns = batch

    with pytest.raises(BatchReadyError):

        validate_confirmation(
            incoming,
            (sales, returns),
            REPORT_DATE,
        )


def test_modified_file_rejected(batch):

    incoming, sales, returns = batch

    confirm_batch(
        directory=incoming,
        report_date=REPORT_DATE,
    )

    with sales.open("ab") as handle:

        handle.write(b"modified")

    with pytest.raises(BatchReadyError):

        validate_confirmation(
            incoming,
            (sales, returns),
            REPORT_DATE,
        )


def test_wrong_date_rejected(batch):

    incoming, sales, returns = batch

    confirm_batch(
        directory=incoming,
        report_date=REPORT_DATE,
    )

    with pytest.raises(BatchReadyError):

        validate_confirmation(
            incoming,
            (sales, returns),
            "2026-11-26",
        )


def test_invalid_confirmation_json(batch):

    incoming, sales, returns = batch

    marker = incoming / READY_FILENAME

    marker.write_text(
        "invalid JSON",
        encoding="utf-8",
    )

    with pytest.raises(BatchReadyError):

        validate_confirmation(
            incoming,
            (sales, returns),
            REPORT_DATE,
        )


def test_report_failure_preserves_files(
    batch,
    tmp_path,
    monkeypatch,
):

    incoming, sales, returns = batch

    archive = tmp_path / "archive"

    mapping = tmp_path / "mapping.json"

    mapping.write_text(
        "{}",
        encoding="utf-8",
    )

    confirm_batch(
        directory=incoming,
        report_date=REPORT_DATE,
    )

    validation = {
        "report_date": REPORT_DATE,
        "sales_sha256": file_hash(sales),
        "returns_sha256": file_hash(returns),
        "mapping_sha256": file_hash(mapping),
        "duplicate": True,
        "existing_run_id": 1,
        "warnings": [],
    }

    monkeypatch.setattr(
        processor,
        "CONFIG_PATH",
        mapping,
    )

    monkeypatch.setattr(
        processor,
        "connect_database",
        lambda: sqlite3.connect(":memory:"),
    )

    monkeypatch.setattr(
        processor,
        "validate_dump_pair",
        lambda *args, **kwargs: validation,
    )

    monkeypatch.setattr(
        processor,
        "load_database",
        lambda **kwargs: {
            "run_id": 1,
            "status": "ALREADY_LOADED",
            "sales_rows": 10,
            "returns_rows": 2,
        },
    )

    def fail_report(*args, **kwargs):

        raise RuntimeError(
            "Simulated report generation failure"
        )

    monkeypatch.setattr(
        processor,
        "generate_reports",
        fail_report,
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated report generation failure",
    ):

        processor.process_batch(
            REPORT_DATE,
            incoming_dir=incoming,
            archive_dir=archive,
            require_confirmation=True,
        )

    assert sales.exists()
    assert returns.exists()

    assert (
        incoming / READY_FILENAME
    ).exists()

    manifests = list(
        archive.glob("*/*/manifest.json")
    )

    assert len(manifests) == 1

    manifest = json.loads(
        manifests[0].read_text(
            encoding="utf-8"
        )
    )

    assert manifest["status"] == "FAILED"

    assert manifest["error_type"] == (
        "RuntimeError"
    )

    assert manifest["incoming_cleanup"] == (
        "PENDING"
    )

# ==========================================
# ADDITIONAL SCHEDULER SAFETY TESTS
# ==========================================

@pytest.mark.parametrize(
    "utc_time,expected",
    [
        ("2026-11-25T18:29:59+00:00", "2026-11-25"),
        ("2026-11-25T18:30:00+00:00", "2026-11-26"),
        ("2026-11-30T18:30:00+00:00", "2026-12-01"),
        ("2026-12-31T18:30:00+00:00", "2027-01-01"),
    ],
)
def test_sri_lanka_date_boundary(
    utc_time,
    expected,
    monkeypatch,
):

    from datetime import datetime

    import src.scheduler as scheduler

    fixed_time = datetime.fromisoformat(utc_time)

    class FixedDateTime(datetime):

        @classmethod
        def now(cls, tz=None):

            return fixed_time.astimezone(tz)

    monkeypatch.setattr(
        scheduler,
        "datetime",
        FixedDateTime,
    )

    assert scheduler.get_report_date() == expected


def test_stale_lock_blocks_processing(tmp_path):

    import os
    import time

    lock = tmp_path / "batch_processing.lock"

    lock.write_text(
        "999999999",
        encoding="utf-8",
    )

    old_time = time.time() - 86400

    os.utime(
        lock,
        (old_time, old_time),
    )

    status, pair = check_readiness(
        incoming_dir=tmp_path,
        lock_path=lock,
    )

    assert status == "LOCKED"
    assert pair is None
    assert lock.exists()


def test_scheduler_requires_confirmation(
    batch,
    monkeypatch,
):

    import src.scheduler as scheduler

    incoming, sales, returns = batch

    monkeypatch.setattr(
        scheduler,
        "files_are_old_enough",
        lambda paths: True,
    )

    status, pair = scheduler.check_readiness(
        incoming_dir=incoming,
        lock_path=incoming / "test.lock",
    )

    assert status == "WAITING_CONFIRMATION"
    assert pair is None


def test_scheduler_confirmed_batch_ready(
    batch,
    monkeypatch,
):

    import src.scheduler as scheduler

    incoming, sales, returns = batch

    confirm_batch(
        directory=incoming,
        report_date=REPORT_DATE,
    )

    monkeypatch.setattr(
        scheduler,
        "get_report_date",
        lambda: REPORT_DATE,
    )

    monkeypatch.setattr(
        scheduler,
        "files_are_old_enough",
        lambda paths: True,
    )

    status, pair = scheduler.check_readiness(
        incoming_dir=incoming,
        lock_path=incoming / "test.lock",
    )

    assert status == "READY"
    assert pair == (sales, returns)

