"""Sales and returns ingestion module."""

from pathlib import Path

import pandas as pd
from openpyxl import load_workbook


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"

SALES_COLUMNS = [
    "Bill No",
    "Location",
    "Customer",
    "Address",
    "Created By",
    "City",
    "Sales Channel",
    "Note",
    "Exchange Ref",
    "Contact No1",
    "Contact No2",
    "Sales Person",
    "Invoice Type",
    "Reference",
    "Delivery Amount",
    "Product",
    "Cost Price",
    "Sales Price",
    "Discount",
    "Exchange",
    "Sold Qty",
    "Cost Amount",
    "Sales Amount",
    "Paid By",
    "Date",
    "Serials",
]

RETURNS_COLUMNS = [
    "#",
    "Outlet",
    "Return Code",
    "Bill No",
    "Warehouse",
    "Customer",
    "Sales Person",
    "Product Description",
    "Cost Price",
    "Sale Price",
    "Discount",
    "Return Qty",
    "Remarks",
    "Payment",
    "Delivery Amount",
    "Cost Amount",
    "Sale Amount",
    "Return Date",
    "Created On",
    "Created By",
]

EXCLUDED_SALES_COLUMNS = [
    "VAT Amount",
    "Total (incl. VAT)",
]


class SchemaValidationError(ValueError):
    """Raised when a source schema is invalid."""


def read_excel_dump(path: Path) -> pd.DataFrame:
    """Read an SOP Excel export without changing it."""

    path = Path(path)

    if not path.is_file():
        raise FileNotFoundError(f"Source file not found: {path.name}")

    workbook = load_workbook(
        path,
        read_only=True,
        data_only=True,
    )

    try:
        if "Report" not in workbook.sheetnames:
            raise SchemaValidationError(
                "Required Report worksheet not found."
            )

        worksheet = workbook["Report"]

        # SOP exports may lack worksheet dimensions.
        worksheet.reset_dimensions()

        rows = worksheet.iter_rows(values_only=True)
        raw_headers = next(rows, ())

        if not raw_headers:
            raise SchemaValidationError("Missing column headers.")

        headers = [
            str(value).strip() if value is not None else ""
            for value in raw_headers
        ]

        if "" in headers:
            raise SchemaValidationError("Empty column header detected.")

        if len(headers) != len(set(headers)):
            raise SchemaValidationError("Duplicate column headers detected.")

        records = []

        for row_number, row in enumerate(rows, start=2):

            if all(value is None for value in row):
                continue

            if len(row) > len(headers):
                if any(value is not None for value in row[len(headers):]):
                    raise SchemaValidationError(
                        f"Unexpected extra values in row {row_number}."
                    )

            record = list(row[:len(headers)])

            record.extend(
                [None] * (len(headers) - len(record))
            )

            records.append(record)

        return pd.DataFrame(
            records,
            columns=headers,
            dtype=object,
        )

    finally:
        workbook.close()


def validate_schema(
    dataframe: pd.DataFrame,
    expected_columns: list[str],
    dataset_name: str,
) -> pd.DataFrame:
    """Validate and arrange columns using header names."""

    missing = [
        column
        for column in expected_columns
        if column not in dataframe.columns
    ]

    unexpected = [
        column
        for column in dataframe.columns
        if column not in expected_columns
    ]

    if missing or unexpected:
        raise SchemaValidationError(
            f"{dataset_name} schema validation failed. "
            f"Missing columns: {missing}. "
            f"Unexpected columns: {unexpected}."
        )

    return dataframe.loc[:, expected_columns].copy()


def load_sales(path: Path = RAW_DIR / "sales.xlsx") -> pd.DataFrame:
    '''Read sales, validate schema and remove verified summary rows.'''

    from src.import_preparation import prepare_sales_rows

    dataframe = read_excel_dump(path)

    dataframe = dataframe.drop(
        columns=EXCLUDED_SALES_COLUMNS,
        errors="ignore",
    )

    dataframe = validate_schema(
        dataframe,
        SALES_COLUMNS,
        "Sales",
    )

    prepared, removed = prepare_sales_rows(dataframe)

    return prepared


def load_sales_with_vat(path: Path = RAW_DIR / "sales.xlsx") -> pd.DataFrame:
    """Preserve explicit VAT fields when present; legacy exports remain readable."""
    from src.import_preparation import prepare_sales_rows

    dataframe = read_excel_dump(path)
    present = [column for column in EXCLUDED_SALES_COLUMNS if column in dataframe.columns]
    if present and len(present) != len(EXCLUDED_SALES_COLUMNS):
        raise SchemaValidationError("Sales export must contain both VAT fields or neither.")
    expected = SALES_COLUMNS + present
    dataframe = validate_schema(dataframe, expected, "Sales")
    prepared, _ = prepare_sales_rows(dataframe)
    return prepared


def load_returns(
    path: Path = RAW_DIR / "returns.xlsx",
) -> pd.DataFrame:
    """Read and validate the returns dataset."""

    dataframe = read_excel_dump(path)

    return validate_schema(
        dataframe,
        RETURNS_COLUMNS,
        "Returns",
    )


def main() -> None:
    """Run ingestion and print non-confidential results."""

    print("\n=== DATA INGESTION ENGINE ===")

    sales = load_sales()
    returns = load_returns()

    print("\nSALES DATA")
    print(f"Rows: {len(sales):,}")
    print(f"Columns: {len(sales.columns)}")
    print("Schema validation: PASSED")

    print("\nRETURNS DATA")
    print(f"Rows: {len(returns):,}")
    print(f"Columns: {len(returns.columns)}")
    print("Schema validation: PASSED")

    vat_columns_remaining = [
        column
        for column in EXCLUDED_SALES_COLUMNS
        if column in sales.columns
    ]

    if vat_columns_remaining:
        raise SchemaValidationError(
            "Unexpected VAT columns remain."
        )

    print("\nVAT COLUMN EXCLUSION: PASSED")
    print("SOURCE FILES: UNCHANGED")
    print("DATA INGESTION: SUCCESSFUL")


if __name__ == "__main__":
    main()
