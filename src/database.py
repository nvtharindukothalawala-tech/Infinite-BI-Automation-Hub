"""Central SQLite analytics database engine."""

from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import hashlib
import sqlite3

import pandas as pd

from src.ingestion import RAW_DIR, load_sales, load_returns, load_sales_with_vat
from src.cleaning import clean_sales, clean_returns
from src.mapping import (
    CONFIG_PATH,
    load_mapping_config,
    map_sales,
    map_returns,
    verify_reconciliation,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]

DATABASE_PATH = (
    PROJECT_ROOT / "database" / "analytics.db"
)

SCHEMA_PATH = (
    PROJECT_ROOT / "database" / "schema.sql"
)


class DatabaseError(ValueError):
    """Raised when database validation fails."""


def file_hash(path):
    """Calculate a source file fingerprint."""

    return hashlib.sha256(
        Path(path).read_bytes()
    ).hexdigest()


def money_to_cents(value):
    """Convert monetary values into integer cents."""

    amount = Decimal(str(value))

    if not amount.is_finite():
        raise DatabaseError("Invalid monetary amount.")

    return int(
        (amount * 100).quantize(
            Decimal("1"),
            rounding=ROUND_HALF_UP,
        )
    )


def optional_text(value):
    """Convert optional fields into SQLite-compatible values."""

    if pd.isna(value):
        return None

    return str(value)


def connect_database(path=DATABASE_PATH):
    """Create a database connection with foreign keys enabled."""

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(
        path,
        timeout=30,
    )

    connection.execute("PRAGMA foreign_keys = ON")

    return connection


def initialize_database(connection):
    """Create the permanent database tables."""

    schema = SCHEMA_PATH.read_text(
        encoding="utf-8-sig"
    )

    connection.executescript(schema)
    # Add nullable fields to legacy databases. NULL means unknown, never zero.
    # Serialize the inspection and ALTER operations to avoid concurrent migration races.
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        columns = {row[1] for row in connection.execute("PRAGMA table_info(fact_sales)")}
        for column in ("vat_amount_cents", "sales_including_vat_cents"):
            if column not in columns:
                connection.execute(f"ALTER TABLE fact_sales ADD COLUMN {column} INTEGER")


def get_entity_id(connection, row):
    """Insert or retrieve a reporting entity."""

    values = (
        str(row["Reporting Entity"]),
        str(row["Sector"]),
        str(row["Segment"]),
    )

    connection.execute(
        """
        INSERT OR IGNORE INTO dim_reporting_entity
        (entity_name, sector, segment)
        VALUES (?, ?, ?)
        """,
        values,
    )

    result = connection.execute(
        """
        SELECT entity_id
        FROM dim_reporting_entity
        WHERE entity_name = ?
          AND sector = ?
          AND segment = ?
        """,
        values,
    ).fetchone()

    return result[0]


def get_date_id(connection, value):
    """Insert or retrieve a calendar date."""

    timestamp = pd.Timestamp(value)
    date_id = timestamp.date().isoformat()

    connection.execute(
        """
        INSERT OR IGNORE INTO dim_date
        (date_id, year, month, day)
        VALUES (?, ?, ?, ?)
        """,
        (
            date_id,
            timestamp.year,
            timestamp.month,
            timestamp.day,
        ),
    )

    return date_id


def insert_sales(connection, run_id, sales):
    """Insert validated sales transaction lines."""

    records = []

    for line_no, row in enumerate(
        sales.to_dict("records"),
        start=1,
    ):

        entity_id = get_entity_id(
            connection, row
        )

        date_id = get_date_id(
            connection, row["Date"]
        )

        records.append((
            run_id,
            line_no,
            entity_id,
            date_id,
            str(row["Bill No"]),
            pd.Timestamp(row["Date"]).isoformat(),
            str(row["Location"]),
            str(row["Product"]),
            optional_text(row["Sales Channel"]),
            optional_text(row["Paid By"]),
            float(row["Sold Qty"]),
            money_to_cents(row["Sales Amount"]),
            money_to_cents(row["Cost Amount"]),
            money_to_cents(row["VAT Amount"]) if "VAT Amount" in row else None,
            money_to_cents(row["Total (incl. VAT)"]) if "Total (incl. VAT)" in row else None,
        ))

    connection.executemany(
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
            sales_channel,
            payment_method,
            sold_qty,
            sales_amount_cents,
            cost_amount_cents,
            vat_amount_cents,
            sales_including_vat_cents
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        records,
    )


def insert_returns(connection, run_id, returns):
    """Insert validated return transaction lines."""

    records = []

    for line_no, row in enumerate(
        returns.to_dict("records"),
        start=1,
    ):

        entity_id = get_entity_id(
            connection, row
        )

        date_id = get_date_id(
            connection, row["Return Date"]
        )

        records.append((
            run_id,
            line_no,
            entity_id,
            date_id,
            str(row["Bill No"]),
            str(row["Return Code"]),
            pd.Timestamp(row["Created On"]).isoformat(),
            str(row["Warehouse"]),
            str(row["Product Description"]),
            float(row["Return Qty"]),
            money_to_cents(row["Sale Amount"]),
            money_to_cents(row["Cost Amount"]),
        ))

    connection.executemany(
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
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        records,
    )


def reconcile_database(connection, run_id, sales, returns, *, allow_legacy_vat=False):
    """Verify database rows and financial amounts."""

    sales_result = connection.execute(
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

    returns_result = connection.execute(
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

    expected_sales = (
        len(sales),
        sum(map(money_to_cents, sales["Sales Amount"])),
        sum(map(money_to_cents, sales["Cost Amount"])),
    )

    expected_returns = (
        len(returns),
        sum(map(money_to_cents, returns["Sale Amount"])),
        sum(map(money_to_cents, returns["Cost Amount"])),
    )

    if sales_result[:3] != expected_sales:
        raise DatabaseError(
            "Sales database reconciliation failed."
        )

    if returns_result[:3] != expected_returns:
        raise DatabaseError(
            "Returns database reconciliation failed."
        )

    if abs(sales_result[3] - sales["Sold Qty"].sum()) > 0.000001:
        raise DatabaseError(
            "Sales quantity reconciliation failed."
        )

    if abs(returns_result[3] - returns["Return Qty"].sum()) > 0.000001:
        raise DatabaseError(
            "Returns quantity reconciliation failed."
        )

    vat_rows = connection.execute(
        "SELECT vat_amount_cents, sales_including_vat_cents FROM fact_sales "
        "WHERE run_id = ? ORDER BY source_line_no", (run_id,)
    ).fetchall()
    vat_rows = [tuple(row) for row in vat_rows]
    if "VAT Amount" in sales.columns and "Total (incl. VAT)" in sales.columns:
        expected_vat = [
            (money_to_cents(vat), money_to_cents(inclusive))
            for vat, inclusive in sales[["VAT Amount", "Total (incl. VAT)"]].itertuples(index=False, name=None)
        ]
        if vat_rows != expected_vat and not (
            allow_legacy_vat and all(row == (None, None) for row in vat_rows)
        ):
            raise DatabaseError("VAT database reconciliation failed.")
    elif any(row != (None, None) for row in vat_rows):
        raise DatabaseError("Unexpected VAT values in legacy snapshot.")

    violations = connection.execute(
        "PRAGMA foreign_key_check"
    ).fetchall()

    if violations:
        raise DatabaseError(
            "Foreign key validation failed."
        )

    return True


def load_database(
    database_path=DATABASE_PATH,
    sales_path=RAW_DIR / "sales.xlsx",
    returns_path=RAW_DIR / "returns.xlsx",
    mapping_path=CONFIG_PATH,
):
    """Load one validated source snapshot atomically."""

    source_paths = (
        sales_path,
        returns_path,
        mapping_path,
    )

    fingerprints = tuple(
        file_hash(path)
        for path in source_paths
    )

    config = load_mapping_config(mapping_path)

    original_sales = clean_sales(
        load_sales_with_vat(sales_path)
    )

    original_returns = clean_returns(
        load_returns(returns_path)
    )

    sales = map_sales(original_sales, config)
    returns = map_returns(original_returns, config)

    verify_reconciliation(
        original_sales,
        sales,
        ["Sales Amount", "Cost Amount", "Sold Qty"] + [
            field for field in ("VAT Amount", "Total (incl. VAT)") if field in sales.columns
        ],
    )

    verify_reconciliation(
        original_returns,
        returns,
        ["Sale Amount", "Cost Amount", "Return Qty"],
    )

    if fingerprints != tuple(
        file_hash(path) for path in source_paths
    ):
        raise DatabaseError(
            "Source files changed during processing."
        )

    with closing(
        connect_database(database_path)
    ) as connection:

        initialize_database(connection)

        try:
            connection.execute("BEGIN IMMEDIATE")

            existing = connection.execute(
                """
                SELECT run_id
                FROM pipeline_runs
                WHERE sales_sha256 = ?
                  AND returns_sha256 = ?
                  AND mapping_sha256 = ?
                """,
                fingerprints,
            ).fetchone()

            if existing:

                run_id = existing[0]

                reconcile_database(
                    connection,
                    run_id,
                    sales,
                    returns,
                    allow_legacy_vat=True,
                )

                connection.commit()

                return {
                    "run_id": run_id,
                    "status": "ALREADY_LOADED",
                    "sales_rows": len(sales),
                    "returns_rows": len(returns),
                }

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
                    *fingerprints,
                    datetime.now(timezone.utc).isoformat(),
                    len(sales),
                    len(returns),
                ),
            )

            run_id = cursor.lastrowid

            insert_sales(
                connection, run_id, sales
            )

            insert_returns(
                connection, run_id, returns
            )

            reconcile_database(
                connection,
                run_id,
                sales,
                returns,
            )

            connection.commit()

            return {
                "run_id": run_id,
                "status": "LOADED",
                "sales_rows": len(sales),
                "returns_rows": len(returns),
            }

        except Exception:
            connection.rollback()
            raise


def main():
    """Execute the database loading process."""

    result = load_database()

    print("\n=== CENTRAL ANALYTICS DATABASE ===")

    print("Database:", DATABASE_PATH.name)
    print("Run ID:", result["run_id"])
    print("Load status:", result["status"])

    print(f"Sales rows: {result['sales_rows']:,}")
    print(f"Returns rows: {result['returns_rows']:,}")

    print("Financial reconciliation: PASSED")
    print("Foreign key validation: PASSED")
    print("DATABASE PROCESSING: SUCCESSFUL")


if __name__ == "__main__":
    main()
