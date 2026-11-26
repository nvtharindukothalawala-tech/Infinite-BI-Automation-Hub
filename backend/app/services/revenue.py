"""Read-only revenue analytics service."""

from backend.app.dependencies.database import (
    read_only_database,
)

from backend.app.schemas.revenue import (
    DailyRevenueResponse,
)

from src.daily_revenue import (
    build_daily_comparison,
)


class SnapshotNotFoundError(Exception):
    pass


class ReportDateUnavailableError(Exception):
    pass


def get_daily_revenue(run_id, report_date):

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

            raise SnapshotNotFoundError(
                "Snapshot not found."
            )

        coverage = connection.execute(
            """
            SELECT MIN(date_id) AS first_date,
                   MAX(date_id) AS last_date
            FROM (
                SELECT date_id
                FROM fact_sales
                WHERE run_id = ?

                UNION ALL

                SELECT date_id
                FROM fact_returns
                WHERE run_id = ?
            )
            """,
            (run_id, run_id),
        ).fetchone()

        requested_date = report_date.isoformat()

        if (
            coverage["first_date"] is None
            or requested_date < coverage["first_date"]
            or requested_date > coverage["last_date"]
        ):

            raise ReportDateUnavailableError(
                "Requested date is outside the "
                "recorded snapshot date range."
            )

        report = build_daily_comparison(
            connection,
            run_id,
            requested_date,
        )

        result = DailyRevenueResponse.model_validate(
            report
        )

        if not result.reconciled:

            raise ValueError(
                "Revenue reconciliation failed."
            )

        return result
