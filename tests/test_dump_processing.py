"""Automated tests for incoming SOP dump processing."""

import json
import sqlite3

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from openpyxl import Workbook

from src.ingestion import (
    SALES_COLUMNS,
    RETURNS_COLUMNS,
    EXCLUDED_SALES_COLUMNS,
)

from src.dump_detector import (
    DumpDetectionError,
    detect_dump_type,
    is_stable_file,
    read_headers,
    scan_incoming,
    select_dump_pair,
)

from src.dump_validator import (
    DumpValidationError,
    validate_period,
    find_existing_snapshot,
)

from src.batch_processor import (
    BatchProcessingError,
    copy_verified,
    create_batch_directory,
    save_manifest,
)

from src.database import file_hash


def create_workbook(path, headers, sheet="Report"):

    wb = Workbook()

    ws = wb.active
    ws.title = sheet

    ws.append(list(headers))

    wb.save(path)
    wb.close()

    return path


# ==========================================
# DUMP DETECTION TESTS
# ==========================================

def test_detect_sales():

    assert detect_dump_type(
        SALES_COLUMNS
    ) == "sales"


def test_detect_sales_with_vat():

    headers = list(SALES_COLUMNS) + list(
        EXCLUDED_SALES_COLUMNS
    )

    assert detect_dump_type(headers) == "sales"


def test_detect_returns():

    assert detect_dump_type(
        RETURNS_COLUMNS
    ) == "returns"


def test_detect_reordered_columns():

    assert detect_dump_type(
        list(reversed(SALES_COLUMNS))
    ) == "sales"


def test_unknown_schema():

    with pytest.raises(DumpDetectionError):

        detect_dump_type(
            ["Unknown", "Column"]
        )


def test_missing_sales_column():

    with pytest.raises(DumpDetectionError):

        detect_dump_type(
            list(SALES_COLUMNS)[1:]
        )


def test_read_excel_headers(tmp_path):

    path = create_workbook(
        tmp_path / "sales.xlsx",
        SALES_COLUMNS,
    )

    assert read_headers(path) == list(
        SALES_COLUMNS
    )


def test_missing_report_sheet(tmp_path):

    path = create_workbook(
        tmp_path / "wrong_sheet.xlsx",
        SALES_COLUMNS,
        sheet="Sheet1",
    )

    with pytest.raises(DumpDetectionError):

        read_headers(path)


def test_duplicate_headers(tmp_path):

    path = create_workbook(
        tmp_path / "duplicates.xlsx",
        ["Date", "Date"],
    )

    with pytest.raises(DumpDetectionError):

        read_headers(path)


def test_invalid_excel_file(tmp_path):

    path = tmp_path / "invalid.xlsx"

    path.write_text(
        "Not an Excel file",
        encoding="utf-8",
    )

    with pytest.raises(DumpDetectionError):

        read_headers(path)


def test_stable_file(tmp_path):

    path = tmp_path / "sample.xlsx"
    path.write_bytes(b"sample data")

    assert is_stable_file(
        path,
        wait_seconds=0,
    )


def test_empty_file(tmp_path):

    path = tmp_path / "empty.xlsx"
    path.touch()

    assert not is_stable_file(
        path,
        wait_seconds=0,
    )


def test_missing_file(tmp_path):

    assert not is_stable_file(
        tmp_path / "missing.xlsx",
        wait_seconds=0,
    )


def test_scan_valid_pair(tmp_path):

    sales = create_workbook(
        tmp_path / "random_name_1.xlsx",
        SALES_COLUMNS,
    )

    returns = create_workbook(
        tmp_path / "random_name_2.xlsx",
        RETURNS_COLUMNS,
    )

    result = scan_incoming(
        tmp_path,
        wait_seconds=0,
    )

    assert result["invalid"] == []
    assert result["unstable"] == []

    assert select_dump_pair(result) == (
        sales,
        returns,
    )


def test_scan_missing_returns(tmp_path):

    create_workbook(
        tmp_path / "sales.xlsx",
        SALES_COLUMNS,
    )

    result = scan_incoming(
        tmp_path,
        wait_seconds=0,
    )

    with pytest.raises(DumpDetectionError):

        select_dump_pair(result)


def test_scan_multiple_sales(tmp_path):

    for name in ["sales1.xlsx", "sales2.xlsx"]:

        create_workbook(
            tmp_path / name,
            SALES_COLUMNS,
        )

    create_workbook(
        tmp_path / "returns.xlsx",
        RETURNS_COLUMNS,
    )

    result = scan_incoming(
        tmp_path,
        wait_seconds=0,
    )

    with pytest.raises(DumpDetectionError):

        select_dump_pair(result)


def test_ignore_temporary_files(tmp_path):

    path = tmp_path / "~$sales.xlsx"

    path.write_bytes(b"temporary")

    result = scan_incoming(
        tmp_path,
        wait_seconds=0,
    )

    assert all(
        not values
        for values in result.values()
    )


# ==========================================
# REPORTING PERIOD TESTS
# ==========================================

def test_valid_reporting_period():

    df = pd.DataFrame({
        "Date": pd.to_datetime([
            "2026-01-01",
            "2026-01-02",
            "2026-01-03",
        ])
    })

    result = validate_period(
        df,
        "Date",
        date(2026, 1, 3),
    )

    assert result["rows"] == 3

    assert result["first_date"] == "2026-01-01"

    assert result["last_date"] == "2026-01-03"

    assert result["report_day_rows"] == 1


def test_previous_month_accepted():

    df = pd.DataFrame({
        "Date": pd.to_datetime([
            "2025-12-31",
            "2026-01-02",
        ])
    })

    result = validate_period(
        df,
        "Date",
        date(2026, 1, 3),
    )

    assert result["rows"] == 2
    assert result["first_date"] == "2025-12-31"
    assert result["last_date"] == "2026-01-02"
    assert result["report_day_rows"] == 0


def test_cross_month_comparison_accepted():

    from src.dump_validator import (
        missing_comparison_sales_dates,
    )

    df = pd.DataFrame({
        "Date": pd.to_datetime([
            "2026-11-30",
            "2026-12-01",
        ])
    })

    result = validate_period(
        df,
        "Date",
        date(2026, 12, 1),
    )

    assert result["rows"] == 2
    assert result["report_day_rows"] == 1
    assert result["first_date"] == "2026-11-30"
    assert result["last_date"] == "2026-12-01"

    assert missing_comparison_sales_dates(
        df,
        date(2026, 12, 1),
    ) == []


def test_missing_previous_day_detected():

    from src.dump_validator import (
        missing_comparison_sales_dates,
    )

    df = pd.DataFrame({
        "Date": pd.to_datetime([
            "2026-12-01",
        ])
    })

    missing = missing_comparison_sales_dates(
        df,
        date(2026, 12, 1),
    )

    assert missing == ["2026-11-30"]


def test_missing_current_day_detected():

    from src.dump_validator import (
        missing_comparison_sales_dates,
    )

    df = pd.DataFrame({
        "Date": pd.to_datetime([
            "2026-11-30",
        ])
    })

    missing = missing_comparison_sales_dates(
        df,
        date(2026, 12, 1),
    )

    assert missing == ["2026-12-01"]


def test_missing_transaction_date_rejected():

    df = pd.DataFrame({
        "Date": pd.to_datetime([
            "2026-12-01",
            None,
        ])
    })

    with pytest.raises(DumpValidationError):

        validate_period(
            df,
            "Date",
            date(2026, 12, 1),
        )


def test_future_transaction_rejected():

    df = pd.DataFrame({
        "Date": pd.to_datetime([
            "2026-01-04",
        ])
    })

    with pytest.raises(DumpValidationError):

        validate_period(
            df,
            "Date",
            date(2026, 1, 3),
        )


def test_empty_returns_period():

    df = pd.DataFrame({
        "Return Date": pd.Series(
            dtype="datetime64[ns]"
        )
    })

    result = validate_period(
        df,
        "Return Date",
        date(2026, 1, 3),
    )

    assert result["rows"] == 0

    assert result["first_date"] is None

    assert result["last_date"] is None

    assert result["report_day_rows"] == 0


# ==========================================
# SNAPSHOT DUPLICATE TESTS
# ==========================================

@pytest.fixture
def connection():

    conn = sqlite3.connect(":memory:")

    conn.executescript("""
        CREATE TABLE pipeline_runs (
            run_id INTEGER PRIMARY KEY,
            sales_sha256 TEXT,
            returns_sha256 TEXT,
            mapping_sha256 TEXT
        );

        INSERT INTO pipeline_runs VALUES
            (1, 'sales1', 'returns1', 'mapping1'),
            (2, 'sales2', 'returns2', 'mapping1');
    """)

    yield conn

    conn.close()


def test_existing_snapshot(connection):

    result = find_existing_snapshot(
        connection,
        "sales2",
        "returns2",
        "mapping1",
    )

    assert result == 2


def test_new_snapshot(connection):

    result = find_existing_snapshot(
        connection,
        "sales3",
        "returns3",
        "mapping1",
    )

    assert result is None


def test_changed_mapping(connection):

    result = find_existing_snapshot(
        connection,
        "sales2",
        "returns2",
        "mapping2",
    )

    assert result is None


# ==========================================
# ARCHIVING AND MANIFEST TESTS
# ==========================================

def test_verified_file_copy(tmp_path):

    source = tmp_path / "source.xlsx"

    destination = tmp_path / "archived.xlsx"

    source.write_bytes(b"fictional data")

    expected = file_hash(source)

    copy_verified(
        source,
        destination,
        expected,
    )

    assert destination.exists()

    assert file_hash(destination) == expected

    assert source.exists()


def test_reject_incorrect_hash(tmp_path):

    source = tmp_path / "source.xlsx"

    destination = tmp_path / "archived.xlsx"

    source.write_bytes(b"fictional data")

    with pytest.raises(BatchProcessingError):

        copy_verified(
            source,
            destination,
            "incorrect_hash",
        )

    assert not destination.exists()

    assert source.exists()


def test_unique_batch_directories(tmp_path):

    first = create_batch_directory(
        tmp_path,
        "2026-01-03",
    )

    second = create_batch_directory(
        tmp_path,
        "2026-01-03",
    )

    assert first.exists()

    assert second.exists()

    assert first != second


def test_save_manifest(tmp_path):

    path = tmp_path / "manifest.json"

    manifest = {
        "run_id": 1,
        "status": "COMPLETED",
    }

    save_manifest(path, manifest)

    loaded = json.loads(
        path.read_text(encoding="utf-8")
    )

    assert loaded == manifest

    assert not path.with_suffix(".tmp").exists()


def test_update_manifest(tmp_path):

    path = tmp_path / "manifest.json"

    save_manifest(
        path,
        {"status": "PROCESSING"},
    )

    save_manifest(
        path,
        {"status": "COMPLETED"},
    )

    result = json.loads(
        path.read_text(encoding="utf-8")
    )

    assert result["status"] == "COMPLETED"
