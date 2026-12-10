import pandas as pd
import pytest

from src import daily_transaction_consistency as consistency
from src.daily_snapshot_registry import DailySnapshotError


DAY = "2026-12-09"


@pytest.fixture
def transactions(monkeypatch):

    sales = pd.DataFrame([
        {
            "Date": pd.Timestamp(DAY + " 10:00:00"),
            "Bill No": "SALE-001",
            "Location": "Outlet A",
            "Product": "Product A",
            "Sales Channel": "Retail",
            "Paid By": "Cash",
            "Sold Qty": 1,
            "Sales Amount": 1000,
            "Cost Amount": 500,
        },
        {
            "Date": pd.Timestamp(DAY + " 11:00:00"),
            "Bill No": "SALE-002",
            "Location": "Outlet A",
            "Product": "Product B",
            "Sales Channel": "Retail",
            "Paid By": "Cash",
            "Sold Qty": 1,
            "Sales Amount": 2000,
            "Cost Amount": 1000,
        },
    ])

    returns = pd.DataFrame([
        {
            "Return Date": pd.Timestamp(DAY),
            "Created On": pd.Timestamp(DAY + " 12:00:00"),
            "Bill No": "SALE-001",
            "Return Code": "RET-001",
            "Warehouse": "Outlet A",
            "Product Description": "Product A",
            "Return Qty": 1,
            "Sale Amount": 100,
            "Cost Amount": 50,
        },
        {
            "Return Date": pd.Timestamp(DAY),
            "Created On": pd.Timestamp(DAY + " 13:00:00"),
            "Bill No": "SALE-002",
            "Return Code": "RET-002",
            "Warehouse": "Outlet A",
            "Product Description": "Product B",
            "Return Qty": 1,
            "Sale Amount": 200,
            "Cost Amount": 100,
        },
    ])

    stored = {
        "fact_sales": [
            (
                1, DAY, "SALE-001",
                "Entity A", "Fashion", "Retail",
                DAY + "T10:00:00",
                "Outlet A", "Product A",
                "Retail", "Cash", 1.0, 100000, 50000,
            ),
            (
                2, DAY, "SALE-002",
                "Entity A", "Fashion", "Retail",
                DAY + "T11:00:00",
                "Outlet A", "Product B",
                "Retail", "Cash", 1.0, 200000, 100000,
            ),
        ],
        "fact_returns": [
            (
                1, DAY, "SALE-001",
                "Entity A", "Fashion", "Retail",
                "RET-001", DAY + "T12:00:00",
                "Outlet A", "Product A", 1.0, 10000, 5000,
            ),
            (
                2, DAY, "SALE-002",
                "Entity A", "Fashion", "Retail",
                "RET-002", DAY + "T13:00:00",
                "Outlet A", "Product B", 1.0, 20000, 10000,
            ),
        ],
    }

    monkeypatch.setattr(
        consistency,
        "legacy_rows",
        lambda connection, run_id, table: stored[table],
    )

    return sales, returns


def validate(sales, returns):

    return consistency.validate_historical_transactions(
        None,
        sales,
        returns,
        DAY,
        {"run_id": 24},
    )


def test_matching_transactions(transactions):

    sales, returns = transactions
    result = validate(sales, returns)

    assert result["checked"] is True
    assert result["sales_rows"] == 2
    assert result["returns_rows"] == 2


def test_reordered_transactions(transactions):

    sales, returns = transactions

    assert validate(
        sales.iloc[::-1],
        returns.iloc[::-1],
    )["checked"] is True


def test_changed_sales_same_total(transactions):

    sales, returns = transactions

    sales["Sales Amount"] = [1500, 1500]

    with pytest.raises(
        DailySnapshotError,
        match="Historical sales transactions differ",
    ):
        validate(sales, returns)


def test_changed_returns_same_total(transactions):

    sales, returns = transactions

    returns["Sale Amount"] = [150, 150]

    with pytest.raises(
        DailySnapshotError,
        match="Historical returns transactions differ",
    ):
        validate(sales, returns)


def test_changed_bill_number(transactions):

    sales, returns = transactions

    sales.loc[0, "Bill No"] = "DIFFERENT-BILL"

    with pytest.raises(DailySnapshotError):
        validate(sales, returns)


def test_changed_product(transactions):

    sales, returns = transactions

    returns.loc[0, "Product Description"] = "Different product"

    with pytest.raises(DailySnapshotError):
        validate(sales, returns)


def test_duplicate_sales_line(transactions):

    sales, returns = transactions

    sales = pd.concat(
        [sales, sales.iloc[[0]]],
        ignore_index=True,
    )

    with pytest.raises(DailySnapshotError):
        validate(sales, returns)


def test_missing_returns(transactions):

    sales, returns = transactions

    with pytest.raises(DailySnapshotError):
        validate(sales, returns.iloc[:0])


def test_current_day_rows_ignored(transactions):

    sales, returns = transactions

    current = sales.iloc[[0]].copy()
    current["Date"] = pd.Timestamp("2026-12-10 10:00:00")

    sales = pd.concat(
        [sales, current],
        ignore_index=True,
    )

    assert validate(sales, returns)["checked"] is True


def test_no_confirmed_snapshot(transactions):

    sales, returns = transactions

    result = consistency.validate_historical_transactions(
        None, sales, returns, DAY, None,
    )

    assert result["checked"] is False
    assert result["source_completeness_verified"] is False
