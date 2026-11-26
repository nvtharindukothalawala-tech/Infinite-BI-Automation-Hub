"""Read-only reporting date availability service."""

from datetime import date, timedelta

from backend.app.dependencies.database import (
    read_only_database,
)

from backend.app.schemas.reporting_dates import (
    ReportingDateItem,
    ReportingDateListResponse,
)


def get_reporting_dates(run_id: int):

    with read_only_database() as connection:

        connection.execute("BEGIN")

        snapshot = connection.execute(
            """
            SELECT run_id
            FROM pipeline_runs
            WHERE run_id = ?
            """,
            (run_id,),
        ).fetchone()

        if snapshot is None:
            return None

        rows = connection.execute(
            """
            SELECT
                date_id,
                SUM(sales_count) AS sales_rows,
                SUM(returns_count) AS returns_rows
            FROM (
                SELECT
                    date_id,
                    COUNT(*) AS sales_count,
                    0 AS returns_count
                FROM fact_sales
                WHERE run_id = ?
                GROUP BY date_id

                UNION ALL

                SELECT
                    date_id,
                    0 AS sales_count,
                    COUNT(*) AS returns_count
                FROM fact_returns
                WHERE run_id = ?
                GROUP BY date_id
            )
            GROUP BY date_id
            ORDER BY date_id DESC
            """,
            (run_id, run_id),
        ).fetchall()

    available_dates = {
        date.fromisoformat(row["date_id"])
        for row in rows
    }

    records = []

    for row in rows:

        report_date = date.fromisoformat(
            row["date_id"]
        )

        previous_date = (
            report_date - timedelta(days=1)
        )

        records.append(
            ReportingDateItem(
                report_date=report_date,
                sales_rows=row["sales_rows"],
                returns_rows=row["returns_rows"],
                has_sales_records=(
                    row["sales_rows"] > 0
                ),
                has_return_records=(
                    row["returns_rows"] > 0
                ),
                previous_day_has_records=(
                    previous_date in available_dates
                ),
            )
        )

    return ReportingDateListResponse(
        run_id=run_id,
        total=len(records),
        first_date=min(
            available_dates,
            default=None,
        ),
        latest_date=max(
            available_dates,
            default=None,
        ),
        dates=records,
    )
