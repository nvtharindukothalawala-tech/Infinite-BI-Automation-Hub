"""Windows notifications for report readiness."""

import argparse
import ctypes
import os

from src.report_selector import (
    select_report,
    ReportSelectionError,
)

from src.delivery_history import register_report


def build_notification(report, delivery):

    status = delivery["delivery_status"]

    lines = [
        f"Report date: {report['report_date']}",
        f"Database run ID: {report['run_id']}",
        f"Report: {report['filename']}",
        f"Delivery status: {status}",
        "",
    ]

    if not delivery.get("report_hash_matches", False):

        title = "Infinite BI - Report Review Required"

        lines.extend([
            "The report hash has changed.",
            "Review the registered report before proceeding.",
            "Do not distribute this report.",
        ])

        icon = 0x30

    elif status == "BLOCKED":

        title = "Infinite BI - Development Report Ready"

        lines.extend([
            "Report generation and integrity checks passed.",
            "",
            "Company distribution is not approved.",
            "This report is available for internal review only.",
        ])

        icon = 0x30

    elif status == "SENT":

        title = "Infinite BI - Duplicate Report"

        lines.extend([
            "This report has already been marked as sent.",
            "Do not send it again without approval.",
        ])

        icon = 0x40

    elif status == "PREPARED":

        title = "Infinite BI - Delivery Pending"

        lines.extend([
            "This report was already prepared.",
            "Check WhatsApp before attempting another delivery.",
        ])

        icon = 0x30

    elif status == "PENDING":

        title = "Infinite BI - Report Ready"

        lines.extend([
            "The report is ready for manual review.",
            "Review the destination before sending.",
        ])

        icon = 0x40

    else:

        raise ValueError("Unknown delivery status.")

    return {
        "title": title,
        "message": "\n".join(lines),
        "icon": icon,
    }


def show_notification(notification):

    if os.name != "nt":

        raise RuntimeError(
            "Windows is required for desktop notifications."
        )

    ctypes.windll.user32.MessageBoxW(
        None,
        notification["message"],
        notification["title"],
        notification["icon"] | 0x40000,
    )


def main():

    parser = argparse.ArgumentParser(
        description="Report readiness notifications."
    )

    parser.add_argument(
        "--date",
        help="Report date in YYYY-MM-DD format.",
    )

    parser.add_argument(
        "--show",
        action="store_true",
        help="Display the Windows notification dialog.",
    )

    args = parser.parse_args()

    report = select_report(report_date=args.date)

    delivery = register_report(report)

    notification = build_notification(
        report,
        delivery,
    )

    print("\n=== REPORT READINESS NOTIFICATION ===")

    print("Title:", notification["title"])
    print()
    print(notification["message"])

    print("\nNotification preparation: PASSED")
    print("Clipboard modified: NO")
    print("Messages sent: NONE")

    if args.show:

        print("Windows notification: OPENING")

        show_notification(notification)

        print("Windows notification: CLOSED")

    else:

        print("Mode: DRY RUN")

    print("\nNOTIFICATION TEST: COMPLETED")


if __name__ == "__main__":

    try:

        main()

    except ReportSelectionError as error:

        print("NOTIFICATION FAILED:", error)

        raise SystemExit(1)
