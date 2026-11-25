"""Automated tests for the central analytics database."""

from contextlib import closing
from pathlib import Path
import sqlite3

import pandas as pd
import pytest

from src.database import (
    DatabaseError,
    DATABASE_PATH,
    file_hash,
    money_to_cents,
    optional_text,
    connect_database,
    initialize_database,
    get_entity_id,
    get_date_id,
    insert_sales,
    insert_returns,
    reconcile_database,
    load_database,
)

from src.ingestion import RAW_DIR
from src.mapping import CONFIG_PATH


@pytest.fixture
def connection(tmp_path):

    path = tmp_path / "test.db"

    with closing(connect_database(path)) as conn:

        initialize_database(conn)

        yield conn


@pytest.fixture
def sales():

    return pd.DataFrame({
        "Bill No": ["TEST-001", "TEST-001"],
        "Date": pd.to_datetime([
            "2026-11-01 09:00:00",
            "2026-11-01 09:00:00",
        ]),
        "Location": ["Test Outlet", "Test Outlet"],
        "Product": ["Product A", "Product B"],
        "Sales Channel": ["Retail", "Retail"],
        "Paid By": ["Cash", "Cash"],
        "Sold Qty": [1, 2],
        "Sales Amount": [1000.25, 2000.50],
        "Cost Amount": [500.10, 1000.20],
        "Reporting Entity": ["Test Brand", "Test Brand"],
        "Sector": ["Fashion", "Fashion"],
        "Segment": ["Test Segment", "Test Segment"],
    })


@pytest.fixture
def returns():

    return pd.DataFrame({
        "Bill No": ["TEST-001"],
        "Return Code": ["RET-001"],
        "Return Date": pd.to_datetime([
            "2026-11-02"
        ]),
        "Created On": pd.to_datetime([
            "2026-11-02 10:00:00"
        ]),
        "Warehouse": ["Test Warehouse"],
        "Product Description": ["Product A"],
        "Return Qty": [1],
        "Sale Amount": [100.25],
        "Cost Amount": [50.10],
        "Reporting Entity": ["Test Brand"],
        "Sector": ["Fashion"],
        "Segment": ["Test Segment"],
    })


def create_run(connection, sales_count=2,
               returns_count=1, token="a"):

    cursor = connection.execute(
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
            sales_count,
            returns_count,
        ),
    )

    return cursor.lastrowid


def test_database_connection(tmp_path):

    path = tmp_path / "connection.db"

    with closing(connect_database(path)) as conn:

        assert path.exists()

        assert conn.execute(
            "PRAGMA foreign_keys"
        ).fetchone()[0] == 1


def test_schema_tables(connection):

    tables = {
        row[0]
        for row in connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            """
        )
    }

    assert tables == {
        "pipeline_runs",
        "dim_reporting_entity",
        "dim_date",
        "fact_sales",
        "fact_returns",
    }


def test_repeatable_schema_initialization(connection):

    initialize_database(connection)
    initialize_database(connection)

    assert connection.execute(
        "PRAGMA integrity_check"
    ).fetchone()[0] == "ok"


def test_money_to_cents():

    assert money_to_cents(100.25) == 10025
    assert money_to_cents(0) == 0
    assert money_to_cents("10.005") == 1001
    assert money_to_cents("-10.005") == -1001


def test_invalid_money():

    with pytest.raises(DatabaseError):

        money_to_cents(float("inf"))


def test_optional_text():

    assert optional_text(None) is None
    assert optional_text(float("nan")) is None
    assert optional_text("Cash") == "Cash"
    assert optional_text(123) == "123"


def test_file_fingerprint(tmp_path):

    path = tmp_path / "source.txt"

    path.write_text("First version")

    first = file_hash(path)

    assert len(first) == 64
    assert file_hash(path) == first

    path.write_text("Second version")

    assert file_hash(path) != first


def test_reporting_entity_dimension(connection, sales):

    row = sales.iloc[0]

    first = get_entity_id(connection, row)
    second = get_entity_id(connection, row)

    assert first == second

    assert connection.execute(
        "SELECT COUNT(*) FROM dim_reporting_entity"
    ).fetchone()[0] == 1


def test_date_dimension(connection):

    first = get_date_id(
        connection,
        "2026-11-01 09:00:00",
    )

    second = get_date_id(
        connection,
        "2026-11-01 15:00:00",
    )

    assert first == second == "2026-11-01"

    assert connection.execute(
        "SELECT COUNT(*) FROM dim_date"
    ).fetchone()[0] == 1


def test_sales_insertion(connection, sales):

    run_id = create_run(connection)

    insert_sales(connection, run_id, sales)

    result = connection.execute(
        """
        SELECT COUNT(*), SUM(sales_amount_cents)
        FROM fact_sales
        WHERE run_id = ?
        """,
        (run_id,),
    ).fetchone()

    assert result == (2, 300075)


def test_returns_insertion(connection, returns):

    run_id = create_run(connection)

    insert_returns(connection, run_id, returns)

    result = connection.execute(
        """
        SELECT COUNT(*), SUM(return_amount_cents)
        FROM fact_returns
        WHERE run_id = ?
        """,
        (run_id,),
    ).fetchone()

    assert result == (1, 10025)


def test_repeated_bill_numbers_preserved(
    connection, sales
):

    run_id = create_run(connection)

    insert_sales(connection, run_id, sales)

    result = connection.execute(
        """
        SELECT COUNT(*), COUNT(DISTINCT bill_no)
        FROM fact_sales
        """
    ).fetchone()

    assert result == (2, 1)


def test_duplicate_line_protection(connection, sales):

    run_id = create_run(connection)

    insert_sales(connection, run_id, sales)

    with pytest.raises(sqlite3.IntegrityError):

        insert_sales(connection, run_id, sales)


def test_duplicate_snapshot_constraint(connection):

    create_run(connection)

    with pytest.raises(sqlite3.IntegrityError):

        create_run(connection)


def test_foreign_key_enforcement(connection):

    with pytest.raises(sqlite3.IntegrityError):

        connection.execute(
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
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                999,
                1,
                999,
                "2026-11-01",
                "TEST",
                "2026-11-01",
                "Test Outlet",
                "Test Product",
                1,
                10000,
                5000,
            ),
        )


def test_financial_reconciliation(
    connection, sales, returns
):

    run_id = create_run(connection)

    insert_sales(connection, run_id, sales)
    insert_returns(connection, run_id, returns)

    assert reconcile_database(
        connection,
        run_id,
        sales,
        returns,
    )


def test_detect_modified_amount(
    connection, sales, returns
):

    run_id = create_run(connection)

    insert_sales(connection, run_id, sales)
    insert_returns(connection, run_id, returns)

    connection.execute(
        """
        UPDATE fact_sales
        SET sales_amount_cents = 999
        WHERE run_id = ?
          AND source_line_no = 1
        """,
        (run_id,),
    )

    with pytest.raises(DatabaseError):

        reconcile_database(
            connection,
            run_id,
            sales,
            returns,
        )


def test_transaction_rollback(
    connection, sales
):

    with pytest.raises(sqlite3.IntegrityError):

        with connection:

            run_id = create_run(connection)

            insert_sales(connection, run_id, sales)

            # Deliberately trigger a duplicate key.
            insert_sales(connection, run_id, sales)

    for table in [
        "pipeline_runs",
        "dim_reporting_entity",
        "dim_date",
        "fact_sales",
    ]:

        assert connection.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0] == 0


def test_separate_snapshot_storage(
    connection, sales
):

    first = create_run(connection, token="a")
    second = create_run(connection, token="d")

    insert_sales(connection, first, sales)
    insert_sales(connection, second, sales)

    assert first != second

    for run_id in [first, second]:

        assert connection.execute(
            """
            SELECT COUNT(*)
            FROM fact_sales
            WHERE run_id = ?
            """,
            (run_id,),
        ).fetchone()[0] == 2


LOCAL_SOURCES_AVAILABLE = all(
    path.is_file()
    for path in [
        RAW_DIR / "sales.xlsx",
        RAW_DIR / "returns.xlsx",
        CONFIG_PATH,
    ]
)


@pytest.mark.skipif(
    not LOCAL_SOURCES_AVAILABLE,
    reason="Local source files unavailable",
)
def test_actual_database_integration(tmp_path):

    path = tmp_path / "integration.db"

    first = load_database(database_path=path)

    second = load_database(database_path=path)

    assert first["status"] == "LOADED"
    assert second["status"] == "ALREADY_LOADED"

    assert first["run_id"] == second["run_id"]

    with closing(connect_database(path)) as conn:

        assert conn.execute(
            "SELECT COUNT(*) FROM pipeline_runs"
        ).fetchone()[0] == 1

        assert conn.execute(
            "SELECT COUNT(*) FROM fact_sales"
        ).fetchone()[0] == first["sales_rows"]

        assert conn.execute(
            "SELECT COUNT(*) FROM fact_returns"
        ).fetchone()[0] == first["returns_rows"]

        assert conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall() == []

        assert conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"


@pytest.mark.skipif(
    not LOCAL_SOURCES_AVAILABLE,
    reason="Local source files unavailable",
)
def test_failed_load_rolls_back(tmp_path, monkeypatch):

    import src.database as database

    path = tmp_path / "rollback.db"

    def fail_returns(*args, **kwargs):

        raise DatabaseError(
            "Simulated returns insertion failure"
        )

    monkeypatch.setattr(
        database,
        "insert_returns",
        fail_returns,
    )

    with pytest.raises(DatabaseError):

        database.load_database(database_path=path)

    with closing(connect_database(path)) as conn:

        for table in [
            "pipeline_runs",
            "dim_reporting_entity",
            "dim_date",
            "fact_sales",
            "fact_returns",
        ]:

            assert conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0] == 0
