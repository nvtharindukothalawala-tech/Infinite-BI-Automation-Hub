"""Protect historical return coverage in daily imports."""

from decimal import Decimal, ROUND_HALF_UP

from src.daily_snapshot_registry import DailySnapshotError


def validate_historical_returns(
    returns,
    comparison_date,
    historical_snapshot,
):

    if historical_snapshot is None:
        return {
            "checked": False,
            "source_completeness_verified": False,
        }

    historical_rows = returns[
        returns["Return Date"].dt.strftime("%Y-%m-%d")
        == comparison_date
    ]

    actual_rows = len(historical_rows)

    actual_cents = sum(
        int(
            (Decimal(str(value)) * 100).quantize(
                Decimal("1"),
                rounding=ROUND_HALF_UP,
            )
        )
        for value in historical_rows["Sale Amount"]
    )

    expected_rows = historical_snapshot["returns_rows"]
    expected_cents = historical_snapshot["returns_cents"]

    if (
        actual_rows != expected_rows
        or actual_cents != expected_cents
    ):
        raise DailySnapshotError(
            "Historical returns differ from the confirmed "
            "closing snapshot. Review the source export "
            "before processing."
        )

    return {
        "checked": True,
        "returns_rows": actual_rows,
        "returns_cents": actual_cents,
        "source_completeness_verified": False,
    }
