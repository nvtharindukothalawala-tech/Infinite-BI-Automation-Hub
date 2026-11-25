"""Select and validate the latest archived daily report."""

import argparse
import hashlib
import json

from datetime import date, datetime
from io import BytesIO
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]

ARCHIVE_DIR = ROOT / "data" / "archive"

LOCAL_TIMEZONE = ZoneInfo("Asia/Colombo")


class ReportSelectionError(RuntimeError):
    pass


def current_business_date():

    return datetime.now(
        LOCAL_TIMEZONE
    ).date().isoformat()


def calculate_sha256(content):

    return hashlib.sha256(content).hexdigest()


def read_manifest(path):

    try:

        data = json.loads(
            path.read_text(encoding="utf-8-sig")
        )

    except (OSError, ValueError) as error:

        raise ReportSelectionError(
            "Cannot read batch manifest."
        ) from error

    if not isinstance(data, dict):

        raise ReportSelectionError(
            "Invalid manifest structure."
        )

    if data.get("schema_version") != 1:

        raise ReportSelectionError(
            "Unsupported manifest schema."
        )

    return data


def select_latest_manifest(
    report_date=None,
    archive_dir=ARCHIVE_DIR,
):

    report_date = (
        report_date or current_business_date()
    )

    try:

        parsed_date = date.fromisoformat(report_date)

        if parsed_date.isoformat() != report_date:

            raise ValueError("Non-standard date format.")

    except ValueError as error:

        raise ReportSelectionError(
            "Invalid report date."
        ) from error

    day_dir = Path(archive_dir) / report_date

    if not day_dir.is_dir():

        raise ReportSelectionError(
            "No archived batches for the requested date."
        )

    candidates = []

    for path in day_dir.glob("*/manifest.json"):

        data = read_manifest(path)

        if data.get("report_date") != report_date:

            raise ReportSelectionError(
                "Manifest report date mismatch."
            )

        timestamp = data.get("started_at_utc")

        if not timestamp:

            raise ReportSelectionError(
                "Missing batch start timestamp."
            )

        try:

            started = datetime.fromisoformat(timestamp)

            if started.utcoffset() is None:

                raise ValueError("Missing timezone.")

        except (TypeError, ValueError) as error:

            raise ReportSelectionError(
                "Invalid batch start timestamp."
            ) from error

        candidates.append((started, path, data))

    if not candidates:

        raise ReportSelectionError(
            "No batch manifests found."
        )

    candidates.sort(
        key=lambda item: item[0],
        reverse=True,
    )

    if (
        len(candidates) > 1
        and candidates[0][0] == candidates[1][0]
    ):

        raise ReportSelectionError(
            "Latest batch is ambiguous."
        )

    _, path, data = candidates[0]

    # Do not silently fall back to an older report
    # when the most recent batch has failed.
    if data.get("status") != "COMPLETED":

        raise ReportSelectionError(
            "Latest batch is not completed."
        )

    completed_at = data.get("completed_at_utc")

    try:

        completed = datetime.fromisoformat(completed_at)

        if completed.utcoffset() is None:

            raise ValueError("Missing timezone.")

        if completed < candidates[0][0]:

            raise ValueError("Invalid completion time.")

    except (TypeError, ValueError) as error:

        raise ReportSelectionError(
            "Invalid batch completion timestamp."
        ) from error

    return path, data


def validate_archived_report(manifest_path, data):

    validation = data.get("validation")

    if not isinstance(validation, dict):

        raise ReportSelectionError(
            "Missing validation metadata."
        )

    if validation.get("validated") is not True:

        raise ReportSelectionError(
            "Batch data validation has not passed."
        )

    if validation.get("report_date") != data["report_date"]:

        raise ReportSelectionError(
            "Validation report date mismatch."
        )

    run_id = data.get("run_id")

    if type(run_id) is not int or run_id < 1:

        raise ReportSelectionError(
            "Invalid database run ID."
        )

    report_date = data["report_date"]

    expected_filename = (
        f"daily_update_{report_date}_run_{run_id}.png"
    )

    reports = data.get("reports")

    if not isinstance(reports, list):

        raise ReportSelectionError(
            "Missing report entries."
        )

    matches = [
        item
        for item in reports
        if isinstance(item, dict)
        and item.get("filename") == expected_filename
    ]

    if len(matches) != 1:

        raise ReportSelectionError(
            "Matching PNG report is missing or ambiguous."
        )

    entry = matches[0]

    expected_path = (
        Path("reports") / expected_filename
    )

    relative_path = Path(
        str(entry.get("archived_path", "")).replace(
            "\\", "/"
        )
    )

    if relative_path != expected_path:

        raise ReportSelectionError(
            "Unexpected archived report path."
        )

    batch_dir = manifest_path.parent.resolve()

    image_path = (
        batch_dir / relative_path
    ).resolve()

    if not image_path.is_relative_to(batch_dir):

        raise ReportSelectionError(
            "Report path is outside its batch directory."
        )

    if not image_path.is_file():

        raise ReportSelectionError(
            "Archived PNG report not found."
        )

    content = image_path.read_bytes()

    if len(content) != entry.get("size_bytes"):

        raise ReportSelectionError(
            "Report file size mismatch."
        )

    digest = calculate_sha256(content)

    if digest != entry.get("sha256"):

        raise ReportSelectionError(
            "Report SHA256 mismatch."
        )

    try:

        with Image.open(BytesIO(content)) as image:

            if image.format != "PNG":

                raise ValueError("Expected PNG format.")

            width, height = image.size

            image.verify()

        with Image.open(BytesIO(content)) as image:

            image.load()

    except Exception as error:

        raise ReportSelectionError(
            "Report image integrity check failed."
        ) from error

    confirmation = data.get("batch_confirmation") or {}

    batch_confirmed = (
        data.get("confirmation_required") is True
        and confirmation.get("confirmation_type")
        == "USER_CONFIRMED"
        and confirmation.get("report_date")
        == report_date
    )

    return {
        "batch_id": data.get("batch_id"),
        "report_date": report_date,
        "run_id": run_id,
        "report_status": data.get("report_status"),
        "completed_at_utc": data["completed_at_utc"],
        "image_path": str(image_path),
        "filename": expected_filename,
        "sha256": digest,
        "size_bytes": len(content),
        "width": width,
        "height": height,
        "integrity_verified": True,
        "batch_confirmed": batch_confirmed,
        "source_completeness_verified": (
            data.get("source_completeness_verified")
            is True
        ),
        "export_captured_at": data.get(
            "export_captured_at"
        ),
        "delivery_key": (
            f"{report_date}:run:{run_id}"
        ),
        "distribution_enabled": False,
    }


def select_report(
    report_date=None,
    archive_dir=ARCHIVE_DIR,
):

    path, data = select_latest_manifest(
        report_date=report_date,
        archive_dir=archive_dir,
    )

    return validate_archived_report(path, data)


def print_report_summary(report):

    print("\n=== VALIDATED REPORT SELECTOR ===")

    print("Report date:", report["report_date"])
    print("Run ID:", report["run_id"])
    print("Batch ID:", report["batch_id"])
    print("Report status:", report["report_status"])
    print("Image:", report["filename"])

    print(
        "Dimensions:",
        report["width"],
        "x",
        report["height"],
    )

    print("Size:", report["size_bytes"])
    print("SHA256:", report["sha256"])
    print("Report integrity: PASSED")

    print(
        "Batch confirmed:",
        report["batch_confirmed"],
    )

    print(
        "Source completeness verified:",
        report["source_completeness_verified"],
    )

    print(
        "Export capture time:",
        report["export_captured_at"],
    )

    print("Delivery key:", report["delivery_key"])
    print("Distribution enabled: NO")
    print("Clipboard modified: NO")
    print("Messages sent: NONE")

    print("\nREPORT SELECTION: SUCCESSFUL")


if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="Validate archived report metadata."
    )

    parser.add_argument(
        "--date",
        help="Report date in YYYY-MM-DD format.",
    )

    args = parser.parse_args()

    try:

        report = select_report(
            report_date=args.date
        )

        print_report_summary(report)

    except ReportSelectionError as error:

        print("REPORT SELECTION FAILED:", error)

        raise SystemExit(1)
