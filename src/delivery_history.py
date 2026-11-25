"""SQLite delivery tracking for manual WhatsApp distribution."""

import argparse
import sqlite3

from datetime import datetime, timezone
from pathlib import Path

from src.report_selector import (
    select_report,
    ReportSelectionError,
)


ROOT = Path(__file__).resolve().parents[1]

DELIVERY_DB = ROOT / "data" / "delivery_history.db"


def utc_now():

    return datetime.now(
        timezone.utc
    ).isoformat()


def connect_database(db_path=DELIVERY_DB):

    path = Path(db_path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    connection = sqlite3.connect(
        str(path),
        timeout=10,
    )

    connection.row_factory = sqlite3.Row

    return connection


def initialize_database(db_path=DELIVERY_DB):

    connection = connect_database(db_path)

    try:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS deliveries (
                delivery_key TEXT PRIMARY KEY,
                report_date TEXT NOT NULL,
                run_id INTEGER NOT NULL,
                batch_id TEXT NOT NULL,
                filename TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                report_status TEXT NOT NULL,

                delivery_status TEXT NOT NULL
                    CHECK (
                        delivery_status IN (
                            'PENDING',
                            'PREPARED',
                            'SENT',
                            'BLOCKED'
                        )
                    ),

                distribution_enabled INTEGER NOT NULL
                    DEFAULT 0,

                created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL,
                prepared_at_utc TEXT,
                sent_at_utc TEXT,
                destination TEXT,
                notes TEXT
            )
        """)

        connection.commit()

    finally:

        connection.close()


def register_report(report, db_path=DELIVERY_DB):

    initialize_database(db_path)

    now = utc_now()

    enabled = (
        report.get("distribution_enabled") is True
        and report.get("source_completeness_verified") is True
        and report.get("batch_confirmed") is True
        and report.get("integrity_verified") is True
        and bool(report.get("export_captured_at"))
        and report.get("report_status") != "DEVELOPMENT ONLY"
    )

    status = "PENDING" if enabled else "BLOCKED"

    notes = (
        None
        if enabled
        else "Company distribution is not approved."
    )

    connection = connect_database(db_path)

    try:

        connection.execute("""
            INSERT INTO deliveries (
                delivery_key,
                report_date,
                run_id,
                batch_id,
                filename,
                sha256,
                report_status,
                delivery_status,
                distribution_enabled,
                created_at_utc,
                updated_at_utc,
                notes
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)

            ON CONFLICT(delivery_key) DO NOTHING

        """, (
            report["delivery_key"],
            report["report_date"],
            report["run_id"],
            report["batch_id"],
            report["filename"],
            report["sha256"],
            report["report_status"],
            status,
            int(enabled),
            now,
            now,
            notes,
        ))

        connection.commit()

        row = connection.execute("""
            SELECT *
            FROM deliveries
            WHERE delivery_key = ?
        """, (
            report["delivery_key"],
        )).fetchone()

        result = dict(row)

        result["report_hash_matches"] = (
            result["sha256"] == report["sha256"]
        )

        return result

    finally:

        connection.close()


def get_delivery(delivery_key, db_path=DELIVERY_DB):

    initialize_database(db_path)

    connection = connect_database(db_path)

    try:

        row = connection.execute("""
            SELECT *
            FROM deliveries
            WHERE delivery_key = ?
        """, (
            delivery_key,
        )).fetchone()

        return dict(row) if row else None

    finally:

        connection.close()


def list_deliveries(db_path=DELIVERY_DB):

    initialize_database(db_path)

    connection = connect_database(db_path)

    try:

        rows = connection.execute("""
            SELECT *
            FROM deliveries
            ORDER BY report_date DESC, run_id DESC
        """).fetchall()

        return [
            dict(row)
            for row in rows
        ]

    finally:

        connection.close()


def print_delivery(record):

    print("Delivery key:", record["delivery_key"])
    print("Report date:", record["report_date"])
    print("Run ID:", record["run_id"])
    print("Filename:", record["filename"])
    print("Report status:", record["report_status"])
    print("Delivery status:", record["delivery_status"])

    print(
        "Distribution enabled:",
        bool(record["distribution_enabled"])
    )

    if "report_hash_matches" in record:

        print(
            "Registered report hash matches:",
            record["report_hash_matches"],
        )

    print("Created at:", record["created_at_utc"])
    print("Notes:", record["notes"])


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--register-latest",
        action="store_true",
    )

    parser.add_argument(
        "--date",
        help="Report date in YYYY-MM-DD format.",
    )

    parser.add_argument(
        "--list",
        action="store_true",
    )

    args = parser.parse_args()

    if args.register_latest and args.list:

        parser.error("Choose only one operation.")

    if not args.register_latest and not args.list:

        parser.print_help()
        return

    initialize_database()

    if args.register_latest:

        report = select_report(
            report_date=args.date
        )

        record = register_report(report)

        print("\n=== REPORT DELIVERY REGISTRATION ===")

        print_delivery(record)

        print("\nRegistration: SUCCESSFUL")

    elif args.list:

        records = list_deliveries()

        print("\n=== DELIVERY HISTORY ===")
        print("Total records:", len(records))

        for record in records:

            print()

            print_delivery(record)

            print("-" * 40)

    print("\nClipboard modified: NO")
    print("Messages sent: NONE")


if __name__ == "__main__":

    try:

        main()

    except ReportSelectionError as error:

        print("DELIVERY REGISTRATION FAILED:", error)

        raise SystemExit(1)
