"""Date-specific management revenue calculation."""

from contextlib import closing
from datetime import date, timedelta
import argparse

from src.database import connect_database, file_hash
from src.report_metadata import build_report_metadata

from src.mapping import (
    CONFIG_PATH,
    load_mapping_config,
)

from src.revenue import (
    RevenueMetrics,
    validate_run,
    validate_financial_signs,
    reconcile_metrics,
    sum_metrics,
)

from src.reporting import (
    validate_snapshot_config,
    complete_reporting_entities,
    calculate_reporting_groups,
    validate_reporting_groups,
)


class DailyRevenueError(ValueError):
    """Raised when daily revenue validation fails."""


def calculate_daily_metrics(
    connection,
    run_id,
    report_date,
):

    rows = connection.execute(
        """
        WITH sales AS (
            SELECT
                entity_id,
                COUNT(*) AS n,
                SUM(sales_amount_cents) AS amount,
                SUM(cost_amount_cents) AS cost,
                SUM(sold_qty) AS qty
            FROM fact_sales
            WHERE run_id = ?
              AND date_id = ?
            GROUP BY entity_id
        ),
        returns AS (
            SELECT
                entity_id,
                COUNT(*) AS n,
                SUM(return_amount_cents) AS amount,
                SUM(cost_amount_cents) AS cost,
                SUM(return_qty) AS qty
            FROM fact_returns
            WHERE run_id = ?
              AND date_id = ?
            GROUP BY entity_id
        ),
        active AS (
            SELECT entity_id FROM sales
            UNION
            SELECT entity_id FROM returns
        )
        SELECT
            e.entity_name,
            e.sector,
            e.segment,
            COALESCE(s.n, 0),
            COALESCE(r.n, 0),
            COALESCE(s.amount, 0),
            COALESCE(r.amount, 0),
            COALESCE(s.cost, 0),
            COALESCE(r.cost, 0),
            COALESCE(s.qty, 0),
            COALESCE(r.qty, 0)
        FROM active a
        JOIN dim_reporting_entity e
          ON e.entity_id = a.entity_id
        LEFT JOIN sales s
          ON s.entity_id = a.entity_id
        LEFT JOIN returns r
          ON r.entity_id = a.entity_id
        ORDER BY e.entity_name
        """,
        (
            run_id,
            report_date,
            run_id,
            report_date,
        ),
    ).fetchall()

    entities = {}

    for row in rows:

        name, sector, segment = row[:3]

        if name in entities:

            raise DailyRevenueError(
                "Conflicting entity classifications."
            )

        entities[name] = {
            "sector": sector,
            "segment": segment,
            "metrics": RevenueMetrics(
                sales_rows=row[3],
                returns_rows=row[4],
                gross_sales_cents=row[5],
                returns_cents=row[6],
                sales_cost_cents=row[7],
                returns_cost_cents=row[8],
                sold_qty=row[9],
                return_qty=row[10],
            ),
        }

    return entities


def calculate_daily_total(
    connection,
    run_id,
    report_date,
):

    sales = connection.execute(
        """
        SELECT
            COUNT(*),
            COALESCE(SUM(sales_amount_cents), 0),
            COALESCE(SUM(cost_amount_cents), 0),
            COALESCE(SUM(sold_qty), 0)
        FROM fact_sales
        WHERE run_id = ?
          AND date_id = ?
        """,
        (run_id, report_date),
    ).fetchone()

    returns = connection.execute(
        """
        SELECT
            COUNT(*),
            COALESCE(SUM(return_amount_cents), 0),
            COALESCE(SUM(cost_amount_cents), 0),
            COALESCE(SUM(return_qty), 0)
        FROM fact_returns
        WHERE run_id = ?
          AND date_id = ?
        """,
        (run_id, report_date),
    ).fetchone()

    return RevenueMetrics(
        sales_rows=sales[0],
        returns_rows=returns[0],
        gross_sales_cents=sales[1],
        returns_cents=returns[1],
        sales_cost_cents=sales[2],
        returns_cost_cents=returns[2],
        sold_qty=sales[3],
        return_qty=returns[3],
    )


def build_daily_report(
    connection,
    run_id,
    report_date,
    config,
):

    report_date = date.fromisoformat(
        report_date
    ).isoformat()

    active_entities = calculate_daily_metrics(
        connection,
        run_id,
        report_date,
    )

    entities = complete_reporting_entities(
        active_entities,
        config,
    )

    groups = calculate_reporting_groups(
        entities,
        config,
    )

    total = calculate_daily_total(
        connection,
        run_id,
        report_date,
    )

    reconcile_metrics(
        total,
        sum_metrics(
            item["metrics"]
            for item in entities.values()
        ),
    )

    validate_reporting_groups(
        entities,
        groups,
        config,
        total,
    )

    return {
        "date": report_date,
        "entities": entities,
        "groups": groups,
        "total": total,
        "reconciled": True,
    }


def compare_metrics(today, yesterday):

    return {
        "today_cents": today.net_sales_cents,
        "yesterday_cents": yesterday.net_sales_cents,
        "delta_cents": (
            today.net_sales_cents
            - yesterday.net_sales_cents
        ),
    }


def build_daily_comparison(
    connection,
    run_id,
    report_date,
    mapping_path=CONFIG_PATH,
):

    original_hash = validate_snapshot_config(
        connection,
        run_id,
        mapping_path,
    )

    run = validate_run(connection, run_id)

    validate_financial_signs(
        connection,
        run_id,
    )

    config = load_mapping_config(mapping_path)

    today_date = date.fromisoformat(report_date)

    yesterday_date = (
        today_date - timedelta(days=1)
    )

    first_sale, last_sale = connection.execute(
        """
        SELECT MIN(date_id), MAX(date_id)
        FROM fact_sales
        WHERE run_id = ?
        """,
        (run_id,),
    ).fetchone()

    if first_sale is None or last_sale is None:

        raise DailyRevenueError(
            "No sales date coverage available."
        )

    if (
        yesterday_date.isoformat() < first_sale
        or today_date.isoformat() > last_sale
    ):

        raise DailyRevenueError(
            "Requested comparison is outside "
            "observed sales date coverage."
        )

    for table, expected in [
        ("fact_sales", run[1]),
        ("fact_returns", run[2]),
    ]:

        actual = connection.execute(
            f"SELECT COUNT(*) FROM {table} "
            "WHERE run_id = ?",
            (run_id,),
        ).fetchone()[0]

        if actual != expected:

            raise DailyRevenueError(
                "Snapshot row count mismatch."
            )

    today = build_daily_report(
        connection,
        run_id,
        today_date.isoformat(),
        config,
    )

    yesterday = build_daily_report(
        connection,
        run_id,
        yesterday_date.isoformat(),
        config,
    )

    entities = {}

    for name in today["entities"]:

        entities[name] = compare_metrics(
            today["entities"][name]["metrics"],
            yesterday["entities"][name]["metrics"],
        )

    groups = {}

    for name in today["groups"]:

        groups[name] = compare_metrics(
            today["groups"][name],
            yesterday["groups"][name],
        )

    total = compare_metrics(
        today["total"],
        yesterday["total"],
    )

    for field in [
        "today_cents",
        "yesterday_cents",
        "delta_cents",
    ]:

        entity_total = sum(
            item[field]
            for item in entities.values()
        )

        sector_total = (
            groups["FASHION"][field]
            + groups["NON FASHION"][field]
        )

        if not (
            entity_total
            == sector_total
            == groups["GRAND TOTAL"][field]
            == total[field]
        ):

            raise DailyRevenueError(
                f"Comparison reconciliation failed: {field}"
            )

    if file_hash(mapping_path) != original_hash:

        raise DailyRevenueError(
            "Mapping configuration changed."
        )

    metadata = build_report_metadata(
        connection,
        run_id,
        today_date.isoformat(),
    )

    return {
        "metadata": metadata,
        "run_id": run_id,
        "today_date": today_date.isoformat(),
        "yesterday_date": yesterday_date.isoformat(),
        "today": today,
        "yesterday": yesterday,
        "entities": entities,
        "groups": groups,
        "total": total,
        "comparison_mode": (
            "AVAILABLE_TODAY_VS_FULL_RECORDED_YESTERDAY"
        ),
        "source_completeness_verified": False,
        "approval_status": config["approval_status"],
        "report_status": "DEVELOPMENT ONLY",
        "reconciled": True,
    }


def main():

    parser = argparse.ArgumentParser(
        description="Daily revenue comparison"
    )

    parser.add_argument(
        "--run-id",
        required=True,
        type=int,
    )

    parser.add_argument(
        "--date",
        required=True,
    )

    args = parser.parse_args()

    with closing(connect_database()) as conn:

        conn.execute("BEGIN")

        report = build_daily_comparison(
            conn,
            args.run_id,
            args.date,
        )

    today = report["today"]["total"]
    yesterday = report["yesterday"]["total"]

    print("\n=== DAILY REVENUE ENGINE ===")

    print("Snapshot ID:", report["run_id"])
    print("Today:", report["today_date"])
    print("Yesterday:", report["yesterday_date"])

    print("\n=== TRANSACTION COVERAGE ===")

    print("Today's sales lines:", today.sales_rows)
    print("Today's return lines:", today.returns_rows)

    print("Yesterday's sales lines:", yesterday.sales_rows)
    print("Yesterday's return lines:", yesterday.returns_rows)

    print("\n=== REPORT VALIDATION ===")

    print("Reporting entities:", len(report["entities"]))
    print("Reporting groups:", len(report["groups"]))

    print("Today reconciliation: PASSED")
    print("Yesterday reconciliation: PASSED")
    print("Delta reconciliation: PASSED")

    print("Snapshot isolation: PASSED")

    print(
        "Comparison mode:",
        report["comparison_mode"],
    )

    print("Export completeness: NOT VERIFIED")
    print("Report status:", report["report_status"])

    print("\nDAILY REVENUE ENGINE: SUCCESSFUL")


if __name__ == "__main__":
    main()
