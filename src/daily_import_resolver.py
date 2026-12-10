"""Resolve historical data requirements for daily imports."""

from pathlib import Path

from src.daily_transaction_consistency import (
    validate_historical_transactions,
)

from src.daily_returns_protection import (
    validate_historical_returns,
)

from src.daily_import_mode import (
    ONE_DAY,
    detect_import_mode,
)

from src.daily_snapshot_registry import (
    DailySnapshotError,
    get_confirmed_snapshot,
    verify_snapshot_archive,
)


def resolve_daily_import(
    connection,
    sales,
    returns,
    report_date,
    mapping_sha256,
    archive_dir,
):

    result = detect_import_mode(
        sales, returns, report_date
    )

    result["historical_snapshot"] = None
    result["historical_returns_check"] = None
    result["historical_transaction_check"] = None

    if result["import_mode"] == ONE_DAY:

        historical = get_confirmed_snapshot(
            connection,
            result["comparison_date"],
            mapping_sha256,
        )

        verified = verify_snapshot_archive(
            connection,
            result["comparison_date"],
            historical["run_id"],
            Path(archive_dir),
        )

        for key in (
            "run_id",
            "mapping_sha256",
            "sales_rows",
            "returns_rows",
            "revenue_cents",
        ):
            if historical[key] != verified[key]:
                raise DailySnapshotError(
                    "Historical snapshot changed during verification."
                )

        if (
            verified["archive_integrity_verified"] is not True
            or verified["transaction_replay_verified"] is not True
        ):
            raise DailySnapshotError(
                "Historical archive verification failed."
            )

        result["historical_snapshot"] = verified

    if result["import_mode"] != ONE_DAY:

        confirmed = None

        if connection is not None:
            registry = connection.execute(
                """
                SELECT name FROM sqlite_master
                WHERE type = 'table'
                  AND name = 'daily_snapshot_registry'
                """
            ).fetchone()

            if registry is not None:
                selected = connection.execute(
                    """
                    SELECT run_id
                    FROM daily_snapshot_registry
                    WHERE business_date = ?
                      AND status = 'CONFIRMED_CLOSING'
                    """,
                    (result["comparison_date"],),
                ).fetchone()

                if selected is not None:
                    confirmed = get_confirmed_snapshot(
                        connection,
                        result["comparison_date"],
                        mapping_sha256,
                    )

                    verified = verify_snapshot_archive(
                        connection,
                        result["comparison_date"],
                        confirmed["run_id"],
                        Path(archive_dir),
                    )

                    for key in (
                        "run_id",
                        "mapping_sha256",
                        "sales_rows",
                        "returns_rows",
                        "revenue_cents",
                        "returns_cents",
                    ):
                        if confirmed[key] != verified[key]:
                            raise DailySnapshotError(
                                "Historical snapshot changed."
                            )

                    if (
                        verified["archive_integrity_verified"] is not True
                        or verified["transaction_replay_verified"] is not True
                    ):
                        raise DailySnapshotError(
                            "Historical archive verification failed."
                        )

        result["historical_returns_check"] = (
            validate_historical_returns(
                returns,
                result["comparison_date"],
                confirmed,
            )
        )

        result["historical_transaction_check"] = (
            validate_historical_transactions(
                connection,
                sales,
                returns,
                result["comparison_date"],
                confirmed,
            )
        )

    result["historical_validation_passed"] = True

    return result
