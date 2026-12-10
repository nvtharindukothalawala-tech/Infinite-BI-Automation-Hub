"""Read-only validation service for the Data Import Center."""

from collections import Counter
from datetime import date
from pathlib import Path
import hashlib
import os

from src.daily_history_validation import validate_daily_history
from src.daily_import_mode import ImportModeError
from src.daily_snapshot_registry import DailySnapshotError

from src.ingestion import (
    read_excel_dump,
    load_sales,
    load_returns,
    EXCLUDED_SALES_COLUMNS,
)

from src.cleaning import clean_sales, clean_returns
from src.financial_review_integration import review_enabled, REVIEW_NOTICE

from src.mapping import (
    CONFIG_PATH,
    load_mapping_config,
    normalize,
    map_sales,
    map_returns,
    verify_reconciliation,
)

from src.dump_validator import (validate_period, missing_comparison_sales_dates, comparison_coverage_message)


def fingerprint(path):
    """Calculate a source file fingerprint."""

    digest = hashlib.sha256()

    with Path(path).open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def find_mapping_issues(dataframe, column, config, dataset):

    resolved = config["location_mapping"]
    blocked = config["blocked_locations"]

    counts = Counter(
        dataframe[column].map(normalize)
    )

    issues = []

    for location, count in sorted(counts.items()):

        if location in blocked:
            status = "BLOCKED"

        elif location not in resolved:
            status = "UNMAPPED"

        else:
            continue

        issues.append({
            "dataset": dataset,
            "location": location,
            "transaction_count": count,
            "status": status,
        })

    return issues


def validate_import(
    sales_path,
    returns_path,
    report_date,
    mapping_path=CONFIG_PATH,
):
    """Validate an import without writing to the database."""

    sales_path = Path(sales_path)
    returns_path = Path(returns_path)
    mapping_path = Path(mapping_path)

    selected_date = date.fromisoformat(report_date)

    if sales_path.resolve() == returns_path.resolve():
        raise ValueError(
            "Sales and returns must be different files."
        )

    sources = {
        "sales": sales_path,
        "returns": returns_path,
        "mapping": mapping_path,
    }

    hashes = {
        name: fingerprint(path)
        for name, path in sources.items()
    }

    raw_sales = read_excel_dump(sales_path)

    excluded_columns = [
        column
        for column in EXCLUDED_SALES_COLUMNS
        if column in raw_sales.columns
    ]

    review = review_enabled()
    sales = clean_sales(load_sales(sales_path))
    returns = clean_returns(load_returns(returns_path))

    if sales.empty:
        raise ValueError("Sales report is empty.")

    sales_summary = validate_period(
        sales,
        "Date",
        selected_date,
    )

    returns_summary = validate_period(
        returns,
        "Return Date",
        selected_date,
    )

    config = load_mapping_config(mapping_path)

    issues = find_mapping_issues(
        sales,
        "Location",
        config,
        "Sales",
    )

    issues.extend(
        find_mapping_issues(
            returns,
            "Warehouse",
            config,
            "Returns",
        )
    )

    reconciled = False

    if not issues:

        mapped_sales = map_sales(sales, config)
        mapped_returns = map_returns(returns, config)

        verify_reconciliation(
            sales,
            mapped_sales,
            ["Sales Amount", "Cost Amount", "Sold Qty"] + [
                column for column in EXCLUDED_SALES_COLUMNS if column in sales.columns
            ],
        )

        verify_reconciliation(
            returns,
            mapped_returns,
            ["Sale Amount", "Cost Amount", "Return Qty"],
        )

        reconciled = True

    missing = missing_comparison_sales_dates(sales, selected_date)
    warnings = [
        "Source export completeness is not verified."
    ]
    if review:
        warnings.append(REVIEW_NOTICE)

    daily_history = None

    if (
        review
        and os.getenv("INFINITE_DAILY_IMPORT_ENABLED") == "true"
    ):
        try:
            daily_history = validate_daily_history(
                sales,
                returns,
                selected_date.isoformat(),
                hashes["mapping"],
            )

            if daily_history["import_mode"] == "ONE_DAY":
                historical = daily_history["historical_snapshot"]

                warnings.append(
                    "One-day import: using confirmed historical "
                    f"snapshot {historical['run_id']}."
                )

                missing = []

        except (ImportModeError, DailySnapshotError) as error:
            warnings.append(str(error))
            reconciled = False

    if missing:
        warnings.append(comparison_coverage_message(missing))

    if sales_summary["report_day_rows"] == 0:
        warnings.append(
            "No sales recorded for the selected date."
        )

    if returns_summary["report_day_rows"] == 0:
        warnings.append(
            "No returns recorded for the selected date."
        )

    for name, path in sources.items():

        if fingerprint(path) != hashes[name]:
            raise ValueError(
                f"{name} changed during validation."
            )

    return {
        "report_date": selected_date.isoformat(),
        "status": (
            "VALIDATED" if not issues and not missing and reconciled else "REVIEW_REQUIRED"
        ),
        "sales": sales_summary,
        "returns": returns_summary,
        "summary_rows_removed": len(raw_sales) - len(sales),
        "excluded_sales_columns": excluded_columns,
        "mapping_issues": issues,
        "daily_history": daily_history,
        "financial_reconciliation": reconciled,
        "mapping_approval": config["approval_status"],
        "fingerprints": hashes,
        "warnings": warnings,
        "source_completeness_verified": False,
        "confirmation_required": True,
        "distribution_enabled": False,
    }
