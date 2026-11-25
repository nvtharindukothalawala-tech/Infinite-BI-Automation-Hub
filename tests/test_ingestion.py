"""Automated tests for the data ingestion engine."""

import hashlib

import pandas as pd
import pytest
from openpyxl import Workbook

from src.ingestion import (
    SALES_COLUMNS,
    RETURNS_COLUMNS,
    EXCLUDED_SALES_COLUMNS,
    RAW_DIR,
    SchemaValidationError,
    read_excel_dump,
    load_sales,
    load_returns,
)


def create_excel(path, headers, rows):
    """Create a synthetic Excel file for testing."""

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Report"
    worksheet.append(headers)

    for row in rows:
        worksheet.append(row)

    workbook.save(path)
    workbook.close()


def file_hash(path):
    """Calculate a SHA-256 file checksum."""

    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_sales_schema(tmp_path):
    path = tmp_path / "sales.xlsx"

    create_excel(
        path,
        SALES_COLUMNS,
        [[1] * len(SALES_COLUMNS)],
    )

    sales = load_sales(path)

    assert list(sales.columns) == SALES_COLUMNS
    assert sales.shape == (1, 26)


def test_vat_column_removal(tmp_path):
    path = tmp_path / "sales.xlsx"

    headers = SALES_COLUMNS.copy()
    headers[23:23] = EXCLUDED_SALES_COLUMNS

    values = list(range(len(headers)))

    create_excel(path, headers, [values])

    sales = load_sales(path)

    assert len(sales.columns) == 26

    for column in EXCLUDED_SALES_COLUMNS:
        assert column not in sales.columns

    for column in SALES_COLUMNS:
        assert sales.iloc[0][column] == values[headers.index(column)]


def test_returns_schema(tmp_path):
    path = tmp_path / "returns.xlsx"

    create_excel(
        path,
        RETURNS_COLUMNS,
        [[1] * len(RETURNS_COLUMNS)],
    )

    returns = load_returns(path)

    assert list(returns.columns) == RETURNS_COLUMNS
    assert returns.shape == (1, 20)


def test_missing_required_column(tmp_path):
    path = tmp_path / "invalid_sales.xlsx"

    headers = [
        column for column in SALES_COLUMNS
        if column != "Bill No"
    ]

    create_excel(path, headers, [[1] * len(headers)])

    with pytest.raises(SchemaValidationError):
        load_sales(path)


def test_unexpected_column(tmp_path):
    path = tmp_path / "invalid_sales.xlsx"

    headers = SALES_COLUMNS + ["Unexpected Column"]

    create_excel(path, headers, [[1] * len(headers)])

    with pytest.raises(SchemaValidationError):
        load_sales(path)


def test_duplicate_headers(tmp_path):
    path = tmp_path / "duplicate_headers.xlsx"

    create_excel(
        path,
        ["Bill No", "Bill No"],
        [[1, 2]],
    )

    with pytest.raises(SchemaValidationError):
        read_excel_dump(path)


def test_reordered_columns(tmp_path):
    path = tmp_path / "reordered_sales.xlsx"

    headers = list(reversed(SALES_COLUMNS))
    values = list(range(len(headers)))

    create_excel(path, headers, [values])

    sales = load_sales(path)

    assert list(sales.columns) == SALES_COLUMNS

    for column in SALES_COLUMNS:
        assert sales.iloc[0][column] == values[headers.index(column)]


def test_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_sales(tmp_path / "missing.xlsx")


def test_source_file_integrity(tmp_path):
    path = tmp_path / "sales.xlsx"

    create_excel(
        path,
        SALES_COLUMNS,
        [[1] * len(SALES_COLUMNS)],
    )

    before = file_hash(path)

    load_sales(path)

    after = file_hash(path)

    assert before == after


@pytest.mark.skipif(
    not (RAW_DIR / "sales.xlsx").is_file()
    or not (RAW_DIR / "returns.xlsx").is_file(),
    reason="Local SOP exports are unavailable",
)
def test_actual_source_integration():
    sales_path = RAW_DIR / "sales.xlsx"
    returns_path = RAW_DIR / "returns.xlsx"

    sales_hash = file_hash(sales_path)
    returns_hash = file_hash(returns_path)

    raw_sales = read_excel_dump(sales_path)
    raw_returns = read_excel_dump(returns_path)

    sales = load_sales(sales_path)
    returns = load_returns(returns_path)

    assert len(sales) == len(raw_sales)
    assert len(returns) == len(raw_returns)

    assert list(sales.columns) == SALES_COLUMNS
    assert list(returns.columns) == RETURNS_COLUMNS

    pd.testing.assert_frame_equal(
        sales,
        raw_sales.loc[:, SALES_COLUMNS],
    )

    pd.testing.assert_frame_equal(
        returns,
        raw_returns.loc[:, RETURNS_COLUMNS],
    )

    assert file_hash(sales_path) == sales_hash
    assert file_hash(returns_path) == returns_hash
