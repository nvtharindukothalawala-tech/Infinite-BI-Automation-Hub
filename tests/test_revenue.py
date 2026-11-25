"""Automated tests for the revenue calculation engine."""

from contextlib import closing
from decimal import Decimal
from dataclasses import replace

import pytest

from src.database import (
    connect_database,
    initialize_database,
    DATABASE_PATH,
)

from src.revenue import (
    RevenueError,
    RevenueMetrics,
    cents_to_lkr,
    validate_run,
    validate_financial_signs,
    calculate_snapshot,
    calculate_entity_metrics,
    aggregate_classification,
    reconcile_metrics,
    sum_metrics,
    build_revenue_report,
)


@pytest.fixture
def metrics():

    return RevenueMetrics(
        sales_rows=2,
        returns_rows=1,
        gross_sales_cents=100000,
        returns_cents=10000,
        sales_cost_cents=60000,
        returns_cost_cents=5000,
        sold_qty=10,
        return_qty=1,
    )


@pytest.fixture
def connection(tmp_path):

    with closing(
        connect_database(tmp_path / "revenue_test.db")
    ) as conn:

        initialize_database(conn)

        yield conn


def create_snapshot(
    conn,
    token="a",
    sales_amount=100000,
    return_amount=10000,
):

    cursor = conn.execute(
        """
        INSERT INTO pipeline_runs (
            sales_sha256,
            returns_sha256,
            mapping_sha256,
            loaded_at_utc,
            sales_row_count,
            returns_row_count
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            token * 64,
            "b" * 64,
            "c" * 64,
            "2026-11-25T00:00:00+00:00",
            1,
            1,
        ),
    )

    run_id = cursor.lastrowid

    conn.execute(
        """
        INSERT OR IGNORE INTO dim_reporting_entity
        (entity_id, entity_name, sector, segment)
        VALUES (1, 'Test Brand', 'Fashion', 'Test Segment')
        """
    )

    conn.execute(
        """
        INSERT OR IGNORE INTO dim_date
        (date_id, year, month, day)
        VALUES ('2026-11-01', 2026, 11, 1)
        """
    )

    conn.execute(
        """
        INSERT INTO fact_sales (
            run_id,
            source_line_no,
            entity_id,
            date_id,
            bill_no,
            transaction_at,
            source_location,
            product,
            sold_qty,
            sales_amount_cents,
            cost_amount_cents
        )
        VALUES (
            ?, 1, 1, '2026-11-01',
            'TEST-001', '2026-11-01T09:00:00',
            'Test Outlet', 'Test Product',
            10, ?, 60000
        )
        """,
        (run_id, sales_amount),
    )

    conn.execute(
        """
        INSERT INTO fact_returns (
            run_id,
            source_line_no,
            entity_id,
            date_id,
            bill_no,
            return_code,
            created_at,
            source_warehouse,
            product,
            return_qty,
            return_amount_cents,
            cost_amount_cents
        )
        VALUES (
            ?, 1, 1, '2026-11-01',
            'TEST-001', 'RET-001',
            '2026-11-01T10:00:00',
            'Test Warehouse', 'Test Product',
            1, ?, 5000
        )
        """,
        (run_id, return_amount),
    )

    conn.commit()

    return run_id


def test_net_sales(metrics):

    assert metrics.net_sales_cents == 90000


def test_net_cost(metrics):

    assert metrics.net_cost_cents == 55000


def test_gross_profit(metrics):

    assert metrics.gross_profit_cents == 35000


def test_gross_margin(metrics):

    assert metrics.gross_margin_pct == Decimal("38.89")


def test_zero_revenue_margin():

    assert RevenueMetrics().gross_margin_pct is None


def test_net_quantity(metrics):

    assert metrics.net_qty == 9


def test_exact_currency_conversion():

    assert cents_to_lkr(12345) == Decimal("123.45")

    assert cents_to_lkr(-12345) == Decimal("-123.45")


def test_metrics_addition(metrics):

    result = metrics + metrics

    assert result.sales_rows == 4
    assert result.returns_rows == 2
    assert result.net_sales_cents == 180000
    assert result.gross_profit_cents == 70000


def test_weighted_margin():

    first = RevenueMetrics(
        gross_sales_cents=10000,
        sales_cost_cents=5000,
    )

    second = RevenueMetrics(
        gross_sales_cents=90000,
        sales_cost_cents=81000,
    )

    total = sum_metrics([first, second])

    assert total.gross_margin_pct == Decimal("14.00")


def test_empty_aggregation():

    assert sum_metrics([]) == RevenueMetrics()


def test_valid_reconciliation(metrics):

    assert reconcile_metrics(metrics, metrics)


def test_invalid_reconciliation(metrics):

    changed = replace(
        metrics,
        gross_sales_cents=99999,
    )

    with pytest.raises(RevenueError):

        reconcile_metrics(metrics, changed)


def test_quantity_reconciliation(metrics):

    changed = replace(metrics, sold_qty=999)

    with pytest.raises(RevenueError):

        reconcile_metrics(metrics, changed)


def test_unknown_snapshot(connection):

    with pytest.raises(RevenueError):

        validate_run(connection, 999)


def test_snapshot_calculation(connection):

    run_id = create_snapshot(connection)

    result = calculate_snapshot(connection, run_id)

    assert result.sales_rows == 1
    assert result.returns_rows == 1
    assert result.net_sales_cents == 90000
    assert result.gross_profit_cents == 35000


def test_snapshot_isolation(connection):

    first = create_snapshot(
        connection,
        token="a",
        sales_amount=100000,
    )

    second = create_snapshot(
        connection,
        token="d",
        sales_amount=200000,
    )

    first_result = calculate_snapshot(
        connection,
        first,
    )

    second_result = calculate_snapshot(
        connection,
        second,
    )

    assert first_result.net_sales_cents == 90000
    assert second_result.net_sales_cents == 190000


def test_negative_financial_values(connection):

    run_id = create_snapshot(
        connection,
        return_amount=-10000,
    )

    with pytest.raises(RevenueError):

        validate_financial_signs(connection, run_id)


def test_snapshot_row_count_mismatch(connection):

    run_id = create_snapshot(connection)

    connection.execute(
        """
        UPDATE pipeline_runs
        SET sales_row_count = 999
        WHERE run_id = ?
        """,
        (run_id,),
    )

    with pytest.raises(RevenueError):

        calculate_snapshot(connection, run_id)


def test_entity_aggregation(connection):

    run_id = create_snapshot(connection)

    entities = calculate_entity_metrics(
        connection,
        run_id,
    )

    assert len(entities) == 1

    assert (
        entities["Test Brand"]["metrics"].net_sales_cents
        == 90000
    )


def test_sector_aggregation(connection):

    run_id = create_snapshot(connection)

    entities = calculate_entity_metrics(
        connection,
        run_id,
    )

    sectors = aggregate_classification(
        entities,
        "sector",
    )

    assert sectors["Fashion"].net_sales_cents == 90000


def test_segment_aggregation(connection):

    run_id = create_snapshot(connection)

    entities = calculate_entity_metrics(
        connection,
        run_id,
    )

    segments = aggregate_classification(
        entities,
        "segment",
    )

    assert (
        segments["Test Segment"].net_sales_cents
        == 90000
    )


def test_invalid_aggregation_field():

    with pytest.raises(RevenueError):

        aggregate_classification({}, "unknown")


def test_complete_revenue_report(connection):

    run_id = create_snapshot(connection)

    report = build_revenue_report(
        connection,
        run_id,
    )

    assert report["reconciled"] is True
    assert report["total"].net_sales_cents == 90000
    assert len(report["entities"]) == 1
    assert len(report["sectors"]) == 1
    assert len(report["segments"]) == 1


@pytest.mark.skipif(
    not DATABASE_PATH.is_file(),
    reason="Local analytics database unavailable",
)
def test_actual_revenue_integration():

    with closing(
        connect_database(DATABASE_PATH)
    ) as connection:

        row = connection.execute(
            """
            SELECT run_id
            FROM pipeline_runs
            ORDER BY run_id DESC
            LIMIT 1
            """
        ).fetchone()

        if row is None:
            pytest.skip("No validated snapshot available")

        report = build_revenue_report(
            connection,
            row[0],
        )

        assert report["reconciled"] is True

        assert reconcile_metrics(
            report["total"],
            sum_metrics(
                item["metrics"]
                for item in report["entities"].values()
            ),
        )
