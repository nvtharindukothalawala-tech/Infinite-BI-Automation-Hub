"""Tests for safe sales import preparation."""

import pandas as pd
import pytest

from src.import_preparation import prepare_sales_rows


def transaction(**changes):

    row = {
        "Bill No": "TEST-001",
        "Location": "Demo Shop",
        "Product": "Demo Product",
        "Date": "2026-11-26",
        "Sales Amount": 1000.00,
    }

    row.update(changes)

    return row


def summary(label):

    return {
        "Bill No": label,
        "Location": None,
        "Product": None,
        "Date": None,
        "Sales Amount": 1000.00,
    }


def test_remove_page_and_grand_total():

    source = pd.DataFrame([
        summary("Page Total"),
        summary("Grand Total"),
        transaction(),
    ])

    result, removed = prepare_sales_rows(source)

    assert removed == 2
    assert len(result) == 1
    assert result.iloc[0]["Bill No"] == "TEST-001"
    assert result.iloc[0]["Sales Amount"] == 1000.00


def test_preserve_normal_transactions():

    source = pd.DataFrame([
        transaction(),
        transaction(**{"Bill No": "TEST-002"}),
    ])

    result, removed = prepare_sales_rows(source)

    assert removed == 0

    pd.testing.assert_frame_equal(source, result)


def test_missing_location_not_silently_removed():

    source = pd.DataFrame([
        transaction(Location=None),
    ])

    result, removed = prepare_sales_rows(source)

    assert removed == 0
    assert len(result) == 1


def test_total_label_with_transaction_data_preserved():

    source = pd.DataFrame([
        transaction(**{"Bill No": "Grand Total"}),
    ])

    result, removed = prepare_sales_rows(source)

    assert removed == 0
    assert len(result) == 1


def test_case_and_whitespace_normalization():

    source = pd.DataFrame([
        summary(" PAGE TOTAL "),
        summary("grand total"),
        transaction(),
    ])

    result, removed = prepare_sales_rows(source)

    assert removed == 2
    assert len(result) == 1


def test_original_dataframe_unchanged():

    source = pd.DataFrame([
        summary("Page Total"),
        transaction(),
    ])

    before = source.copy(deep=True)

    prepare_sales_rows(source)

    pd.testing.assert_frame_equal(
        source,
        before,
    )


def test_financial_values_preserved():

    source = pd.DataFrame([
        summary("Grand Total"),
        transaction(**{"Sales Amount": 1234.56}),
        transaction(**{"Sales Amount": 789.12}),
    ])

    result, removed = prepare_sales_rows(source)

    assert removed == 1
    assert result["Sales Amount"].tolist() == [
        1234.56,
        789.12,
    ]


def test_unknown_summary_label_preserved():

    source = pd.DataFrame([
        summary("Unknown Total"),
        transaction(),
    ])

    result, removed = prepare_sales_rows(source)

    assert removed == 0
    assert len(result) == 2


def test_missing_required_schema_rejected():

    source = pd.DataFrame({
        "Bill No": ["TEST-001"],
    })

    with pytest.raises(ValueError):
        prepare_sales_rows(source)


def test_empty_optional_summary_fields():

    source = pd.DataFrame([
        {
            **summary("Page Total"),
            "Location": "",
            "Product": " ",
            "Date": "",
        },
        transaction(),
    ])

    result, removed = prepare_sales_rows(source)

    assert removed == 1
    assert len(result) == 1
