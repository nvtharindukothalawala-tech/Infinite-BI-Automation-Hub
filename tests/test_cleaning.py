"""Automated tests for the data cleaning engine."""

from datetime import datetime
import hashlib

import pandas as pd
import pytest

from src.ingestion import (
    SALES_COLUMNS,
    RETURNS_COLUMNS,
    EXCLUDED_SALES_COLUMNS,
    RAW_DIR,
    load_sales,
    load_returns,
)

from src.cleaning import (
    SALES_NUMERIC_COLUMNS,
    RETURNS_NUMERIC_COLUMNS,
    DataQualityError,
    clean_sales,
    clean_returns,
    quality_summary,
    parse_date,
)


@pytest.fixture
def sales_data():

    record = dict.fromkeys(SALES_COLUMNS, None)

    record.update({
        "Bill No": "TEST-001",
        "Location": "Test Outlet",
        "Product": "Test Product",
        "Date": "2026-11-21 09:30:00",
    })

    for column in SALES_NUMERIC_COLUMNS:
        record[column] = 100

    return pd.DataFrame(
        [record, record.copy()],
        columns=SALES_COLUMNS,
    )


@pytest.fixture
def returns_data():

    record = dict.fromkeys(RETURNS_COLUMNS, None)

    record.update({
        "#": 1,
        "Return Code": "TEST-RETURN-001",
        "Bill No": "TEST-001",
        "Warehouse": "Test Warehouse",
        "Product Description": "Test Product",
        "Return Date": datetime(2026, 11, 21),
        "Created On": datetime(2026, 11, 21, 10, 30),
    })

    for column in RETURNS_NUMERIC_COLUMNS:
        record[column] = 50

    return pd.DataFrame(
        [record],
        columns=RETURNS_COLUMNS,
    )


def test_sales_date_conversion(sales_data):

    result = clean_sales(sales_data)

    assert pd.api.types.is_datetime64_any_dtype(
        result["Date"]
    )

    assert result.iloc[0]["Date"] == pd.Timestamp(
        "2026-11-21 09:30:00"
    )


def test_returns_date_conversion(returns_data):

    result = clean_returns(returns_data)

    for column in ["Return Date", "Created On"]:

        assert pd.api.types.is_datetime64_any_dtype(
            result[column]
        )


def test_supported_date_formats():

    assert parse_date("2026-11-21") == pd.Timestamp(
        "2026-11-21"
    )

    assert parse_date(
        datetime(2026, 11, 21)
    ) == pd.Timestamp("2026-11-21")

    assert pd.isna(parse_date("invalid-date"))

    assert pd.isna(parse_date(None))


def test_invalid_sales_date(sales_data):

    sales_data.loc[0, "Date"] = "invalid-date"

    with pytest.raises(DataQualityError):
        clean_sales(sales_data)


def test_invalid_returns_date(returns_data):

    returns_data["Return Date"] = "invalid-date"

    with pytest.raises(DataQualityError):
        clean_returns(returns_data)


def test_missing_critical_field(sales_data):

    sales_data.loc[0, "Location"] = None

    with pytest.raises(DataQualityError):
        clean_sales(sales_data)


def test_numeric_string_conversion(sales_data):

    sales_data["Sales Amount"] = ["100.50", "200.75"]

    result = clean_sales(sales_data)

    assert pd.api.types.is_numeric_dtype(
        result["Sales Amount"]
    )

    assert result["Sales Amount"].tolist() == [
        100.50,
        200.75,
    ]


def test_invalid_numeric_value(sales_data):

    sales_data["Sales Amount"] = ["invalid", "100"]

    with pytest.raises(DataQualityError):
        clean_sales(sales_data)


def test_missing_numeric_value(sales_data):

    sales_data["Cost Amount"] = [None, 100]

    with pytest.raises(DataQualityError):
        clean_sales(sales_data)


def test_infinite_numeric_value(sales_data):

    sales_data["Sales Amount"] = [
        float("inf"),
        100,
    ]

    with pytest.raises(DataQualityError):
        clean_sales(sales_data)


def test_boolean_numeric_value(sales_data):

    sales_data["Sales Amount"] = [True, False]

    with pytest.raises(DataQualityError):
        clean_sales(sales_data)


def test_negative_value_preservation(sales_data):

    sales_data.loc[0, "Sales Amount"] = -100

    result = clean_sales(sales_data)

    assert result.iloc[0]["Sales Amount"] == -100

    summary = quality_summary(
        result,
        SALES_NUMERIC_COLUMNS,
    )

    assert summary["negative_values"]["Sales Amount"] == 1


def test_optional_missing_values(sales_data):

    result = clean_sales(sales_data)

    assert result["Note"].isna().all()
    assert result["Serials"].isna().all()


def test_duplicate_rows_preserved(sales_data):

    result = clean_sales(sales_data)

    assert len(result) == len(sales_data)

    summary = quality_summary(
        result,
        SALES_NUMERIC_COLUMNS,
    )

    assert summary["exact_duplicates"] == 1


def test_repeated_bill_numbers_preserved(sales_data):

    sales_data.loc[1, "Product"] = "Another Product"

    result = clean_sales(sales_data)

    summary = quality_summary(
        result,
        SALES_NUMERIC_COLUMNS,
    )

    assert len(result) == 2
    assert summary["exact_duplicates"] == 0
    assert summary["repeated_bill_numbers"] == 1


def test_original_dataframe_unchanged(sales_data):

    original = sales_data.copy(deep=True)

    clean_sales(sales_data)

    pd.testing.assert_frame_equal(
        original,
        sales_data,
    )


def test_schema_preservation(sales_data, returns_data):

    sales = clean_sales(sales_data)
    returns = clean_returns(returns_data)

    assert list(sales.columns) == SALES_COLUMNS
    assert list(returns.columns) == RETURNS_COLUMNS

    for column in EXCLUDED_SALES_COLUMNS:
        assert column not in sales.columns


def test_financial_total_preservation(sales_data):

    original_total = pd.to_numeric(
        sales_data["Sales Amount"]
    ).sum()

    result = clean_sales(sales_data)

    assert result["Sales Amount"].sum() == original_total


@pytest.mark.skipif(
    not (RAW_DIR / "sales.xlsx").is_file()
    or not (RAW_DIR / "returns.xlsx").is_file(),
    reason="Local SOP exports unavailable",
)
def test_actual_cleaning_integration():

    sales_path = RAW_DIR / "sales.xlsx"
    returns_path = RAW_DIR / "returns.xlsx"

    def checksum(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    sales_hash = checksum(sales_path)
    returns_hash = checksum(returns_path)

    raw_sales = load_sales()
    raw_returns = load_returns()

    sales = clean_sales(raw_sales)
    returns = clean_returns(raw_returns)

    assert len(sales) == len(raw_sales)
    assert len(returns) == len(raw_returns)

    assert sales.shape[1] == 26
    assert returns.shape[1] == 20

    assert sales["Date"].notna().all()
    assert returns["Return Date"].notna().all()
    assert returns["Created On"].notna().all()

    for column in SALES_NUMERIC_COLUMNS:

        assert sales[column].sum() == pytest.approx(
            pd.to_numeric(raw_sales[column]).sum(),
            rel=0,
            abs=0.005,
        )

    for column in RETURNS_NUMERIC_COLUMNS:

        assert returns[column].sum() == pytest.approx(
            pd.to_numeric(raw_returns[column]).sum(),
            rel=0,
            abs=0.005,
        )

    assert checksum(sales_path) == sales_hash
    assert checksum(returns_path) == returns_hash
