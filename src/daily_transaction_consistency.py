"""Compare uploaded historical transactions with confirmed snapshots."""

from collections import Counter

import pandas as pd

from src.database import money_to_cents, optional_text
from src.daily_financial_metrics import legacy_rows
from src.daily_snapshot_registry import DailySnapshotError


def sales_signature(row):

    timestamp = pd.Timestamp(row["Date"])

    return (
        timestamp.date().isoformat(),
        str(row["Bill No"]),
        timestamp.isoformat(),
        str(row["Location"]),
        str(row["Product"]),
        optional_text(row["Sales Channel"]),
        optional_text(row["Paid By"]),
        float(row["Sold Qty"]),
        money_to_cents(row["Sales Amount"]),
        money_to_cents(row["Cost Amount"]),
    )


def return_signature(row):

    return (
        pd.Timestamp(row["Return Date"]).date().isoformat(),
        str(row["Bill No"]),
        str(row["Return Code"]),
        pd.Timestamp(row["Created On"]).isoformat(),
        str(row["Warehouse"]),
        str(row["Product Description"]),
        float(row["Return Qty"]),
        money_to_cents(row["Sale Amount"]),
        money_to_cents(row["Cost Amount"]),
    )


def stored_signatures(connection, run_id, day, table):

    return Counter(
        row[1:3] + row[6:]
        for row in legacy_rows(connection, run_id, table)
        if row[1] == day
    )


def validate_historical_transactions(
    connection,
    sales,
    returns,
    comparison_date,
    historical_snapshot,
):

    if historical_snapshot is None:
        return {
            "checked": False,
            "source_completeness_verified": False,
        }

    run_id = historical_snapshot["run_id"]

    historical_sales = sales[
        sales["Date"].dt.strftime("%Y-%m-%d")
        == comparison_date
    ]

    historical_returns = returns[
        returns["Return Date"].dt.strftime("%Y-%m-%d")
        == comparison_date
    ]

    datasets = (
        (
            "sales",
            "fact_sales",
            historical_sales,
            sales_signature,
        ),
        (
            "returns",
            "fact_returns",
            historical_returns,
            return_signature,
        ),
    )

    for label, table, frame, signature in datasets:

        expected = stored_signatures(
            connection,
            run_id,
            comparison_date,
            table,
        )

        actual = Counter(
            signature(row)
            for row in frame.to_dict("records")
        )

        if expected != actual:

            missing = sum((expected - actual).values())
            unexpected = sum((actual - expected).values())

            raise DailySnapshotError(
                f"Historical {label} transactions differ "
                f"from confirmed snapshot {run_id}. "
                f"Missing or changed lines: {missing}. "
                f"Unexpected or changed lines: {unexpected}. "
                "Review the source export before processing."
            )

    return {
        "checked": True,
        "run_id": run_id,
        "sales_rows": len(historical_sales),
        "returns_rows": len(historical_returns),
        "source_completeness_verified": False,
    }
