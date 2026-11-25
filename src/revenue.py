"""Snapshot-specific revenue calculation engine."""

from contextlib import closing
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

from src.database import connect_database


class RevenueError(ValueError):
    """Raised when revenue validation fails."""


@dataclass(frozen=True)
class RevenueMetrics:

    sales_rows: int = 0
    returns_rows: int = 0

    gross_sales_cents: int = 0
    returns_cents: int = 0

    sales_cost_cents: int = 0
    returns_cost_cents: int = 0

    sold_qty: float = 0
    return_qty: float = 0

    @property
    def net_sales_cents(self):

        return (
            self.gross_sales_cents
            - self.returns_cents
        )

    @property
    def net_cost_cents(self):

        return (
            self.sales_cost_cents
            - self.returns_cost_cents
        )

    @property
    def gross_profit_cents(self):

        return (
            self.net_sales_cents
            - self.net_cost_cents
        )

    @property
    def gross_margin_pct(self):

        if self.net_sales_cents == 0:
            return None

        return (
            Decimal(self.gross_profit_cents)
            / Decimal(self.net_sales_cents)
            * Decimal("100")
        ).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )

    @property
    def net_qty(self):

        return self.sold_qty - self.return_qty

    def __add__(self, other):

        if not isinstance(other, RevenueMetrics):
            return NotImplemented

        return RevenueMetrics(
            sales_rows=self.sales_rows + other.sales_rows,
            returns_rows=self.returns_rows + other.returns_rows,

            gross_sales_cents=(
                self.gross_sales_cents
                + other.gross_sales_cents
            ),

            returns_cents=(
                self.returns_cents
                + other.returns_cents
            ),

            sales_cost_cents=(
                self.sales_cost_cents
                + other.sales_cost_cents
            ),

            returns_cost_cents=(
                self.returns_cost_cents
                + other.returns_cost_cents
            ),

            sold_qty=self.sold_qty + other.sold_qty,

            return_qty=self.return_qty + other.return_qty,
        )


def cents_to_lkr(value):
    """Convert integer cents to exact decimal LKR."""

    return Decimal(value) / Decimal("100")


def validate_run(connection, run_id):
    """Verify that the requested snapshot exists."""

    row = connection.execute(
        """
        SELECT
            run_id,
            sales_row_count,
            returns_row_count
        FROM pipeline_runs
        WHERE run_id = ?
        """,
        (run_id,),
    ).fetchone()

    if row is None:

        raise RevenueError(
            f"Database snapshot {run_id} does not exist."
        )

    return row


def validate_financial_signs(connection, run_id):
    """Reject unsupported negative financial values."""

    checks = [
        (
            "fact_sales",
            "sales_amount_cents",
        ),
        (
            "fact_sales",
            "cost_amount_cents",
        ),
        (
            "fact_sales",
            "sold_qty",
        ),
        (
            "fact_returns",
            "return_amount_cents",
        ),
        (
            "fact_returns",
            "cost_amount_cents",
        ),
        (
            "fact_returns",
            "return_qty",
        ),
    ]

    for table, column in checks:

        count = connection.execute(
            f"""
            SELECT COUNT(*)
            FROM {table}
            WHERE run_id = ?
              AND (
                  {column} < 0
                  OR {column} IS NULL
              )
            """,
            (run_id,),
        ).fetchone()[0]

        if count:

            raise RevenueError(
                f"{table}.{column}: "
                f"{count} unsupported financial values."
            )

    return True


def calculate_snapshot(connection, run_id):
    """Calculate financial totals for one snapshot."""

    run = validate_run(connection, run_id)

    validate_financial_signs(
        connection,
        run_id,
    )

    sales = connection.execute(
        """
        SELECT
            COUNT(*),
            COALESCE(SUM(sales_amount_cents), 0),
            COALESCE(SUM(cost_amount_cents), 0),
            COALESCE(SUM(sold_qty), 0)
        FROM fact_sales
        WHERE run_id = ?
        """,
        (run_id,),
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
        """,
        (run_id,),
    ).fetchone()

    if sales[0] != run[1]:

        raise RevenueError(
            "Sales snapshot row count mismatch."
        )

    if returns[0] != run[2]:

        raise RevenueError(
            "Returns snapshot row count mismatch."
        )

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


def calculate_entity_metrics(connection, run_id):
    """Aggregate sales and returns by reporting entity."""

    validate_run(connection, run_id)

    validate_financial_signs(
        connection,
        run_id,
    )

    rows = connection.execute(
        """
        WITH sales AS (

            SELECT
                entity_id,
                COUNT(*) AS sales_rows,
                SUM(sales_amount_cents) AS gross_sales,
                SUM(cost_amount_cents) AS sales_cost,
                SUM(sold_qty) AS sold_qty
            FROM fact_sales
            WHERE run_id = ?
            GROUP BY entity_id

        ),

        returns AS (

            SELECT
                entity_id,
                COUNT(*) AS returns_rows,
                SUM(return_amount_cents) AS return_amount,
                SUM(cost_amount_cents) AS returns_cost,
                SUM(return_qty) AS return_qty
            FROM fact_returns
            WHERE run_id = ?
            GROUP BY entity_id

        ),

        active_entities AS (

            SELECT entity_id FROM sales

            UNION

            SELECT entity_id FROM returns

        )

        SELECT
            e.entity_name,
            e.sector,
            e.segment,

            COALESCE(s.sales_rows, 0),
            COALESCE(r.returns_rows, 0),

            COALESCE(s.gross_sales, 0),
            COALESCE(r.return_amount, 0),

            COALESCE(s.sales_cost, 0),
            COALESCE(r.returns_cost, 0),

            COALESCE(s.sold_qty, 0),
            COALESCE(r.return_qty, 0)

        FROM active_entities a

        JOIN dim_reporting_entity e
          ON a.entity_id = e.entity_id

        LEFT JOIN sales s
          ON a.entity_id = s.entity_id

        LEFT JOIN returns r
          ON a.entity_id = r.entity_id

        ORDER BY e.entity_name
        """,
        (run_id, run_id),
    ).fetchall()

    result = {}

    for row in rows:

        entity, sector, segment = row[:3]

        if entity in result:

            raise RevenueError(
                "Multiple classifications for one entity."
            )

        result[entity] = {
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

    return result


def aggregate_classification(entities, field):
    """Aggregate entities by sector or segment."""

    if field not in {"sector", "segment"}:

        raise RevenueError(
            "Unsupported classification field."
        )

    result = {}

    for details in entities.values():

        name = details[field]

        result[name] = (
            result.get(name, RevenueMetrics())
            + details["metrics"]
        )

    return result


def reconcile_metrics(expected, actual):
    """Validate calculated totals against base totals."""

    exact_fields = [
        "sales_rows",
        "returns_rows",
        "gross_sales_cents",
        "returns_cents",
        "sales_cost_cents",
        "returns_cost_cents",
        "net_sales_cents",
        "net_cost_cents",
        "gross_profit_cents",
    ]

    for field in exact_fields:

        if getattr(expected, field) != getattr(actual, field):

            raise RevenueError(
                f"Revenue reconciliation failed: {field}"
            )

    for field in ["sold_qty", "return_qty"]:

        difference = abs(
            getattr(expected, field)
            - getattr(actual, field)
        )

        if difference > 0.000001:

            raise RevenueError(
                f"Quantity reconciliation failed: {field}"
            )

    return True


def sum_metrics(metrics):
    """Combine financial metrics without averaging margins."""

    result = RevenueMetrics()

    for item in metrics:

        result = result + item

    return result


def build_revenue_report(connection, run_id):
    """Build and reconcile all financial aggregations."""

    total = calculate_snapshot(
        connection,
        run_id,
    )

    entities = calculate_entity_metrics(
        connection,
        run_id,
    )

    sectors = aggregate_classification(
        entities,
        "sector",
    )

    segments = aggregate_classification(
        entities,
        "segment",
    )

    reconcile_metrics(
        total,
        sum_metrics(
            item["metrics"]
            for item in entities.values()
        ),
    )

    reconcile_metrics(
        total,
        sum_metrics(sectors.values()),
    )

    reconcile_metrics(
        total,
        sum_metrics(segments.values()),
    )

    return {
        "run_id": run_id,
        "total": total,
        "entities": entities,
        "sectors": sectors,
        "segments": segments,
        "reconciled": True,
    }


def main():

    import argparse

    parser = argparse.ArgumentParser(
        description="Calculate snapshot revenue"
    )

    parser.add_argument(
        "--run-id",
        type=int,
        required=True,
    )

    args = parser.parse_args()

    with closing(connect_database()) as connection:

        report = build_revenue_report(
            connection,
            args.run_id,
        )

    total = report["total"]

    print("\n=== REVENUE CALCULATION ENGINE ===")

    print("Snapshot ID:", report["run_id"])
    print("Sales rows:", total.sales_rows)
    print("Returns rows:", total.returns_rows)

    print("Reporting entities:", len(report["entities"]))
    print("Sectors:", len(report["sectors"]))
    print("Segments:", len(report["segments"]))

    print("\n=== FINANCIAL VALIDATION ===")

    print("Financial sign validation: PASSED")
    print("Net sales calculation: PASSED")
    print("Net cost calculation: PASSED")
    print("Gross profit calculation: PASSED")
    print("Gross margin calculation: COMPLETED")

    print("\n=== AGGREGATION RECONCILIATION ===")

    print("Entity reconciliation: PASSED")
    print("Sector reconciliation: PASSED")
    print("Segment reconciliation: PASSED")

    print("Financial totals reconciled:", report["reconciled"])

    print("Revenue basis: Sales Amount minus Sale Amount")
    print("Production approval: PENDING")

    print("\nREVENUE ENGINE: SUCCESSFUL")


if __name__ == "__main__":
    main()
