"""Non-blocking report readiness integration."""

import argparse
import json
import subprocess
import sys
import os

from src.report_selector import select_report

from src.delivery_history import (
    DELIVERY_DB,
    register_report,
    connect_database,
    utc_now,
)

from src.report_notification import (
    build_notification,
)


def claim_notification(delivery_key, db_path=DELIVERY_DB):

    connection = connect_database(db_path)

    try:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS notification_events (
                delivery_key TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                created_at_utc TEXT NOT NULL,
                updated_at_utc TEXT NOT NULL
            )
        """)

        now = utc_now()

        result = connection.execute("""
            INSERT INTO notification_events (
                delivery_key,
                status,
                created_at_utc,
                updated_at_utc
            )
            VALUES (?, 'CLAIMED', ?, ?)
            ON CONFLICT(delivery_key) DO NOTHING
        """, (
            delivery_key,
            now,
            now,
        ))

        claimed = result.rowcount == 1

        connection.commit()

        return claimed

    finally:

        connection.close()


def update_notification_status(
    delivery_key,
    status,
    db_path=DELIVERY_DB,
):

    connection = connect_database(db_path)

    try:

        connection.execute("""
            UPDATE notification_events
            SET status = ?,
                updated_at_utc = ?
            WHERE delivery_key = ?
        """, (
            status,
            utc_now(),
            delivery_key,
        ))

        connection.commit()

    finally:

        connection.close()


def launch_notification(notification):

    if os.name != "nt":

        raise RuntimeError(
            "Windows is required for desktop notifications."
        )

    worker = (
        "import json, sys; "
        "from src.report_notification import show_notification; "
        "show_notification(json.loads(sys.argv[1]))"
    )

    return subprocess.Popen(
        [
            sys.executable,
            "-c",
            worker,
            json.dumps(notification),
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


def process_delivery(
    report_date=None,
    show=False,
    db_path=DELIVERY_DB,
):

    report = select_report(
        report_date=report_date
    )

    delivery = register_report(
        report,
        db_path=db_path,
    )

    notification = build_notification(
        report,
        delivery,
    )

    key = report["delivery_key"]

    result = {
        "delivery_key": key,
        "delivery_status": delivery["delivery_status"],
        "notification_status": "DRY_RUN",
        "distribution_enabled": False,
    }

    if not delivery["report_hash_matches"]:

        result["notification_status"] = "HASH_MISMATCH"

        return result

    if delivery["delivery_status"] == "SENT":

        result["notification_status"] = "ALREADY_SENT"

        return result

    if not show:

        return result

    if not claim_notification(key, db_path):

        result["notification_status"] = "DUPLICATE_SKIPPED"

        return result

    try:

        launch_notification(notification)

    except Exception:

        update_notification_status(
            key,
            "FAILED_REVIEW_REQUIRED",
            db_path,
        )

        raise

    update_notification_status(
        key,
        "LAUNCHED",
        db_path,
    )

    result["notification_status"] = "LAUNCHED"

    return result


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument("--date")

    parser.add_argument(
        "--show",
        action="store_true",
    )

    args = parser.parse_args()

    result = process_delivery(
        report_date=args.date,
        show=args.show,
    )

    print("\n=== SCHEDULER DELIVERY INTEGRATION ===")

    for key, value in result.items():

        print(f"{key}: {value}")

    print("Clipboard modified: NO")
    print("Messages sent: NONE")

    print("\nDELIVERY INTEGRATION: COMPLETED")


if __name__ == "__main__":

    main()
