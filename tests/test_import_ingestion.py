"""Excel ingestion integration tests using fictional data."""

import hashlib

import pytest
from openpyxl import Workbook

from src.ingestion import (
    SALES_COLUMNS,
    EXCLUDED_SALES_COLUMNS,
    load_sales,
)

from src.cleaning import (
    clean_sales,
    DataQualityError,
)


def make_transaction(**changes):

    row = dict.fromkeys(SALES_COLUMNS)

    row.update({
        "Bill No": "TEST-001",
        "Location": "Demo Shop",
        "Product": "Demo Product",
        "Date": "2026-11-26 10:30:00",
        "Delivery Amount": 0,
        "Cost Price": 500,
        "Sales Price": 1000,
        "Discount": 0,
        "Sold Qty": 1,
        "Cost Amount": 500,
        "Sales Amount": 1000,
    })

    row.update(changes)

    return row


def make_summary(label):

    row = dict.fromkeys(SALES_COLUMNS)

    row["Bill No"] = label
    row["Sales Amount"] = 1000

    return row


def create_workbook(path, rows, extra_columns=False):

    columns = list(SALES_COLUMNS)

    if extra_columns:
        columns.extend(EXCLUDED_SALES_COLUMNS)

    wb = Workbook()
    ws = wb.active
    ws.title = "Report"

    ws.append(columns)

    for row in rows:
        ws.append([
            row.get(column)
            for column in columns
        ])

    wb.save(path)
    wb.close()


def digest(path):

    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def test_excel_summary_rows_removed(tmp_path):

    path = tmp_path / "sales.xlsx"

    create_workbook(path, [
        make_summary("Page Total"),
        make_summary("Grand Total"),
        make_transaction(),
    ])

    result = clean_sales(load_sales(path))

    assert len(result) == 1
    assert result["Sales Amount"].sum() == 1000


def test_vat_columns_excluded(tmp_path):

    path = tmp_path / "sales.xlsx"

    row = make_transaction()

    row["VAT Amount"] = 180
    row["Total (incl. VAT)"] = 1180

    create_workbook(
        path,
        [row],
        extra_columns=True,
    )

    result = load_sales(path)

    assert list(result.columns) == SALES_COLUMNS
    assert result["Sales Amount"].sum() == 1000


def test_original_excel_unchanged(tmp_path):

    path = tmp_path / "sales.xlsx"

    create_workbook(path, [
        make_summary("Grand Total"),
        make_transaction(),
    ])

    original_hash = digest(path)

    clean_sales(load_sales(path))

    assert digest(path) == original_hash


def test_invalid_transaction_still_rejected(tmp_path):

    path = tmp_path / "sales.xlsx"

    create_workbook(path, [
        make_transaction(Location=None),
    ])

    with pytest.raises(DataQualityError):
        clean_sales(load_sales(path))


def test_unknown_summary_still_rejected(tmp_path):

    path = tmp_path / "sales.xlsx"

    create_workbook(path, [
        make_summary("Unknown Total"),
        make_transaction(),
    ])

    with pytest.raises(DataQualityError):
        clean_sales(load_sales(path))


def test_financial_totals_preserved(tmp_path):

    path = tmp_path / "sales.xlsx"

    create_workbook(path, [
        make_summary("Page Total"),
        make_summary("Grand Total"),
        make_transaction(),
        make_transaction(**{
            "Bill No": "TEST-002",
            "Sales Amount": 2500,
        }),
    ])

    result = clean_sales(load_sales(path))

    assert len(result) == 2
    assert result["Sales Amount"].sum() == 3500
