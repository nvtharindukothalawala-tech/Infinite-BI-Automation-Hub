"""Data cleaning and validation engine."""

from datetime import date, datetime
from numbers import Real
import math

import pandas as pd

from src.ingestion import load_sales, load_returns, EXCLUDED_SALES_COLUMNS


SALES_NUMERIC_COLUMNS = [
    "Delivery Amount",
    "Cost Price",
    "Sales Price",
    "Discount",
    "Sold Qty",
    "Cost Amount",
    "Sales Amount",
]

RETURNS_NUMERIC_COLUMNS = [
    "Delivery Amount",
    "Cost Price",
    "Sale Price",
    "Discount",
    "Return Qty",
    "Cost Amount",
    "Sale Amount",
]

SALES_REQUIRED_FIELDS = [
    "Bill No",
    "Location",
    "Product",
    "Date",
]

RETURNS_REQUIRED_FIELDS = [
    "#",
    "Return Code",
    "Bill No",
    "Warehouse",
    "Product Description",
    "Return Date",
]


class DataQualityError(ValueError):
    """Raised when critical data validation fails."""


def is_missing(value):
    """Identify missing or empty values."""

    if isinstance(value, str):
        return not value.strip()

    return bool(pd.isna(value))


def parse_date(value):
    """Convert supported SOP dates into timestamps."""

    if is_missing(value):
        return pd.NaT

    if isinstance(value, (datetime, date)):
        return pd.Timestamp(value)

    if isinstance(value, str):
        value = value.strip()

        formats = [
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d",
            "%Y-%m-%d %H:%M:%S.%f",
        ]

        for date_format in formats:
            try:
                return pd.Timestamp(
                    datetime.strptime(value, date_format)
                )
            except ValueError:
                continue

    return pd.NaT


def validate_required_fields(df, columns, dataset_name):
    """Reject missing critical transaction fields."""

    for column in columns:

        missing = df[column].map(is_missing).sum()

        if missing:
            raise DataQualityError(
                f"{dataset_name}: {column} contains "
                f"{missing} missing critical values."
            )


def convert_dates(df, columns, dataset_name):
    """Standardize dates without silently dropping rows."""

    for column in columns:

        converted = pd.to_datetime(
            df[column].map(parse_date),
            errors="coerce",
        )

        invalid = converted.isna().sum()

        if invalid:
            raise DataQualityError(
                f"{dataset_name}: {column} contains "
                f"{invalid} invalid or missing dates."
            )

        df[column] = converted

    return df


def convert_numeric_fields(df, columns, dataset_name):
    """Validate financial and quantity fields."""

    for column in columns:

        converted = pd.to_numeric(
            df[column],
            errors="coerce",
        )

        invalid = converted.map(
            lambda value: (
                isinstance(value, bool)
                or not isinstance(value, Real)
                or not math.isfinite(value)
            )
        ).sum()

        boolean_count = df[column].map(
            lambda value: isinstance(value, bool)
        ).sum()

        if invalid or boolean_count:
            raise DataQualityError(
                f"{dataset_name}: {column} contains "
                "invalid or missing numeric values."
            )

        df[column] = converted

    return df


def quality_summary(df, numeric_columns):
    """Generate aggregate data quality statistics."""

    missing = {
        column: int(df[column].map(is_missing).sum())
        for column in df.columns
    }

    return {
        "rows": len(df),
        "columns": len(df.columns),
        "exact_duplicates": int(df.duplicated().sum()),
        "repeated_bill_numbers": int(
            df["Bill No"].duplicated().sum()
        ),
        "missing_values": {
            column: count
            for column, count in missing.items()
            if count > 0
        },
        "negative_values": {
            column: int((df[column] < 0).sum())
            for column in numeric_columns
        },
    }


def clean_sales(dataframe):
    """Clean sales while preserving transaction rows."""

    df = dataframe.copy(deep=True)

    validate_required_fields(
        df,
        SALES_REQUIRED_FIELDS,
        "Sales",
    )

    df = convert_dates(df, ["Date"], "Sales")

    df = convert_numeric_fields(
        df,
        SALES_NUMERIC_COLUMNS,
        "Sales",
    )

    vat_fields = [field for field in EXCLUDED_SALES_COLUMNS if field in df.columns]
    if vat_fields:
        if len(vat_fields) != len(EXCLUDED_SALES_COLUMNS):
            raise DataQualityError("Both VAT fields are required together.")
        df = convert_numeric_fields(df, vat_fields, "Sales")
        from decimal import Decimal, ROUND_HALF_UP
        def cents(value):
            return int((Decimal(str(value)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        for amount, vat, inclusive in df[["Sales Amount", *vat_fields]].itertuples(index=False, name=None):
            if cents(amount) + cents(vat) != cents(inclusive):
                raise DataQualityError("Sales Amount + VAT Amount does not match Total (incl. VAT). Review source rounding or adjustments.")

    if len(df) != len(dataframe):
        raise DataQualityError(
            "Sales transaction count changed."
        )

    return df


def clean_returns(dataframe):
    """Clean returns while preserving transaction rows."""

    df = dataframe.copy(deep=True)

    validate_required_fields(
        df,
        RETURNS_REQUIRED_FIELDS,
        "Returns",
    )

    df = convert_dates(
        df,
        ["Return Date", "Created On"],
        "Returns",
    )

    df = convert_numeric_fields(
        df,
        RETURNS_NUMERIC_COLUMNS,
        "Returns",
    )

    if len(df) != len(dataframe):
        raise DataQualityError(
            "Returns transaction count changed."
        )

    return df


def print_summary(name, summary):
    """Print non-confidential quality statistics."""

    print(f"\n=== {name} CLEANING SUMMARY ===")
    print(f"Rows: {summary['rows']:,}")
    print(f"Columns: {summary['columns']}")
    print(
        "Exact duplicate rows:",
        summary["exact_duplicates"],
    )
    print(
        "Repeated bill numbers:",
        summary["repeated_bill_numbers"],
    )

    print("\nMissing optional values:")

    for column, count in summary["missing_values"].items():
        print(f"  {column}: {count:,}")

    print("\nNegative numeric values:")

    for column, count in summary["negative_values"].items():
        print(f"  {column}: {count}")

    print("\nDate validation: PASSED")
    print("Numeric validation: PASSED")
    print("Transaction count preservation: PASSED")


def main():
    """Run the cleaning engine."""

    raw_sales = load_sales()
    raw_returns = load_returns()

    sales = clean_sales(raw_sales)
    returns = clean_returns(raw_returns)

    print_summary(
        "SALES",
        quality_summary(
            sales,
            SALES_NUMERIC_COLUMNS,
        ),
    )

    print_summary(
        "RETURNS",
        quality_summary(
            returns,
            RETURNS_NUMERIC_COLUMNS,
        ),
    )

    print("\n=== FINAL VALIDATION ===")

    print("Sales date type:", sales["Date"].dtype)
    print(
        "Return date type:",
        returns["Return Date"].dtype,
    )

    print("Sales rows preserved:", len(sales) == len(raw_sales))
    print(
        "Returns rows preserved:",
        len(returns) == len(raw_returns),
    )

    print("\nDATA CLEANING: SUCCESSFUL")


if __name__ == "__main__":
    main()
