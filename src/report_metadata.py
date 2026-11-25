"""Shared timestamp metadata for management reports."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo


LOCAL_TIMEZONE = ZoneInfo("Asia/Colombo")


def format_local_time(value):

    if not value:
        return "Not available"

    dt = datetime.fromisoformat(
        str(value).replace("Z", "+00:00")
    )

    if dt.tzinfo is None:

        # SOP transaction timestamps are assumed
        # to use Sri Lanka local time.
        dt = dt.replace(tzinfo=LOCAL_TIMEZONE)

    dt = dt.astimezone(LOCAL_TIMEZONE)

    return dt.strftime(
        "%Y-%m-%d %I:%M:%S %p"
    )


def build_report_metadata(
    connection,
    run_id,
    report_date,
):

    now = datetime.now(timezone.utc)

    latest_sale = connection.execute(
        """
        SELECT MAX(transaction_at)
        FROM fact_sales
        WHERE run_id = ?
          AND date_id = ?
        """,
        (run_id, report_date),
    ).fetchone()[0]

    latest_return = connection.execute(
        """
        SELECT MAX(date_id)
        FROM fact_returns
        WHERE run_id = ?
          AND date_id <= ?
        """,
        (run_id, report_date),
    ).fetchone()[0]

    snapshot = connection.execute(
        """
        SELECT loaded_at_utc
        FROM pipeline_runs
        WHERE run_id = ?
        """,
        (run_id,),
    ).fetchone()

    if snapshot is None:
        raise ValueError("Snapshot not found.")

    loaded_at = datetime.fromisoformat(
        str(snapshot[0]).replace("Z", "+00:00")
    )

    if loaded_at.tzinfo is None:
        loaded_at = loaded_at.replace(
            tzinfo=timezone.utc
        )

    return {
        "timezone": "Asia/Colombo",
        "generated_utc": now.isoformat(
            timespec="seconds"
        ),
        "generated_local": format_local_time(now),
        "latest_sale": latest_sale,
        "latest_sale_local": format_local_time(
            latest_sale
        ),
        "latest_return_date": (
            latest_return or "Not available"
        ),
        "snapshot_loaded_local": format_local_time(
            loaded_at
        ),
        "export_captured_at": None,
        "source_completeness_verified": False,
    }
