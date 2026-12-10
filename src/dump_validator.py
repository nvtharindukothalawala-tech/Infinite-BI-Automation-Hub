"""Validate incoming SOP dump batches before processing."""

import argparse
import os

from src.daily_import_resolver import resolve_daily_import
from src.daily_snapshot_registry import DailySnapshotError
from src.daily_import_mode import ImportModeError

from contextlib import closing
from datetime import date
from pathlib import Path

from src.dump_detector import (
    scan_incoming,
    select_dump_pair,
    INCOMING_DIR,
)

from src.ingestion import (
    load_sales,
    load_returns,
)

from src.cleaning import (
    clean_sales,
    clean_returns,
)

from src.database import (
    connect_database,
    file_hash,
)

from src.mapping import CONFIG_PATH


class DumpValidationError(ValueError):
    """Raised when an incoming batch fails validation."""


def validate_period(dataframe, column, report_date):

    dates = dataframe[column].dt.date

    invalid = dates.isna() | (dates > report_date)

    if invalid.any():

        raise DumpValidationError(
            f"{column}: transactions outside "
            "the requested reporting period."
        )

    if len(dataframe) == 0:

        return {
            "rows": 0,
            "first_date": None,
            "last_date": None,
            "report_day_rows": 0,
        }

    return {
        "rows": len(dataframe),
        "first_date": dates.min().isoformat(),
        "last_date": dates.max().isoformat(),
        "report_day_rows": int(
            (dates == report_date).sum()
        ),
    }


def missing_comparison_sales_dates(dataframe, report_date):
    """Conservative coverage gate: a missing sales day is not verified zero sales."""
    from datetime import timedelta
    observed = set(dataframe["Date"].dt.date.dropna())
    required = (report_date - timedelta(days=1), report_date)
    return [day.isoformat() for day in required if day not in observed]


def comparison_coverage_message(missing):
    return ("Sales export has no transactions for required date(s): "
            + ", ".join(missing)
            + ". Select the matching reporting date or export both days again. "
              "A genuine zero-sales day requires separate source verification.")


def find_existing_snapshot(
    connection,
    sales_hash,
    returns_hash,
    mapping_hash,
):

    result = connection.execute(
        """
        SELECT run_id
        FROM pipeline_runs
        WHERE sales_sha256 = ?
          AND returns_sha256 = ?
          AND mapping_sha256 = ?
        """,
        (
            sales_hash,
            returns_hash,
            mapping_hash,
        ),
    ).fetchone()

    return result[0] if result else None


def validate_dump_pair(
    sales_path,
    returns_path,
    report_date,
    connection,
    mapping_path=CONFIG_PATH,
    *,
    expected_daily_history=None,
    archive_dir=None,
):

    report_date = date.fromisoformat(report_date)

    sales_path = Path(sales_path)
    returns_path = Path(returns_path)

    if sales_path.resolve() == returns_path.resolve():

        raise DumpValidationError(
            "Sales and returns files must be different."
        )

    sales_hash = file_hash(sales_path)
    returns_hash = file_hash(returns_path)
    mapping_hash = file_hash(mapping_path)

    sales = clean_sales(
        load_sales(sales_path)
    )

    returns = clean_returns(
        load_returns(returns_path)
    )

    if sales.empty:

        raise DumpValidationError(
            "Sales dump is empty."
        )

    sales_summary = validate_period(
        sales,
        "Date",
        report_date,
    )

    returns_summary = validate_period(
        returns,
        "Return Date",
        report_date,
    )

    missing = missing_comparison_sales_dates(sales, report_date)
    daily_history = None

    if expected_daily_history is not None:

        if (
            os.getenv("INFINITE_DAILY_IMPORT_ENABLED") != "true"
            or os.getenv("INFINITE_FINANCIAL_REVIEW_ENABLED") != "true"
        ):
            raise DumpValidationError(
                "Daily import review mode is disabled."
            )

        if archive_dir is None:
            raise DumpValidationError(
                "Historical archive directory is required."
            )

        try:
            daily_history = resolve_daily_import(
                connection,
                sales,
                returns,
                report_date.isoformat(),
                mapping_hash,
                archive_dir,
            )

        except (DailySnapshotError, ImportModeError) as error:
            raise DumpValidationError(str(error)) from error

        if daily_history != expected_daily_history:
            raise DumpValidationError(
                "Historical import selection changed. Revalidate."
            )

        if daily_history["import_mode"] == "ONE_DAY":
            missing = []

    if missing:
        raise DumpValidationError(comparison_coverage_message(missing))

    if file_hash(sales_path) != sales_hash:

        raise DumpValidationError(
            "Sales file changed during validation."
        )

    if file_hash(returns_path) != returns_hash:

        raise DumpValidationError(
            "Returns file changed during validation."
        )

    if file_hash(mapping_path) != mapping_hash:

        raise DumpValidationError(
            "Mapping changed during validation."
        )

    existing_run = find_existing_snapshot(
        connection,
        sales_hash,
        returns_hash,
        mapping_hash,
    )

    warnings = []

    if sales_summary["report_day_rows"] == 0:

        warnings.append(
            "No sales recorded for the report date."
        )

    if returns_summary["report_day_rows"] == 0:

        warnings.append(
            "No returns recorded for the report date."
        )

    return {
        "report_date": report_date.isoformat(),
        "period_start": min(sales_summary["first_date"], returns_summary["first_date"] or sales_summary["first_date"]),
        "sales": sales_summary,
        "returns": returns_summary,
        "sales_sha256": sales_hash,
        "returns_sha256": returns_hash,
        "mapping_sha256": mapping_hash,
        "daily_history": daily_history,
        "existing_run_id": existing_run,
        "duplicate": existing_run is not None,
        "warnings": warnings,
        "source_completeness_verified": False,
        "validated": True,
    }


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--date",
        required=True,
    )

    args = parser.parse_args()

    detected = scan_incoming(INCOMING_DIR)

    sales_path, returns_path = select_dump_pair(
        detected
    )

    with closing(connect_database()) as conn:

        result = validate_dump_pair(
            sales_path,
            returns_path,
            args.date,
            conn,
        )

    print("\n=== INCOMING DUMP VALIDATION ===")

    print("Report date:", result["report_date"])
    print("Period start:", result["period_start"])

    for kind in ["sales", "returns"]:

        summary = result[kind]

        print(f"\n{kind.upper()}")

        print("Rows:", summary["rows"])
        print("First date:", summary["first_date"])
        print("Last date:", summary["last_date"])
        print("Report day rows:", summary["report_day_rows"])

    print("\n=== VALIDATION RESULTS ===")

    print("Schema validation: PASSED")
    print("Data cleaning: PASSED")
    print("Reporting period: PASSED")
    print("File integrity: PASSED")

    print(
        "Duplicate snapshot:",
        "YES" if result["duplicate"] else "NO"
    )

    print(
        "Existing snapshot ID:",
        result["existing_run_id"]
    )

    for warning in result["warnings"]:

        print("WARNING:", warning)

    print("Export completeness: NOT VERIFIED")
    print("Database modifications: NONE")

    print("\nDUMP VALIDATION: SUCCESSFUL")


if __name__ == "__main__":
    main()
