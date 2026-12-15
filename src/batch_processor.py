"""Process incoming SOP dumps into validated local reports."""

import argparse
import json
import shutil
import os

from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from src.dump_detector import (
    scan_incoming,
    select_dump_pair,
    INCOMING_DIR,
)

from src.dump_validator import validate_dump_pair

from src.batch_ready import (
    READY_FILENAME,
    validate_confirmation,
)

from src.database import (
    connect_database,
    load_database,
    file_hash,
)

from src.mapping import CONFIG_PATH
from src.financial_distribution import financial_generation_distribution_enabled
from src.excel_report import generate_reports
from src.image_report import generate_image
from src.financial_review_integration import (
    review_enabled, require_sales_source, generate_batch_review,
)


ROOT = Path(__file__).resolve().parents[1]

ARCHIVE_DIR = ROOT / "data/archive"
LOCK_PATH = ROOT / "data/batch_processing.lock"


class BatchProcessingError(ValueError):
    """Raised when batch processing cannot continue."""


def utc_now():

    return datetime.now(
        timezone.utc
    ).isoformat(timespec="seconds")


def save_manifest(path, manifest):

    path = Path(path)

    temporary = path.with_suffix(".tmp")

    temporary.write_text(
        json.dumps(
            manifest,
            indent=4,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    os.replace(temporary, path)


def create_batch_directory(
    archive_dir,
    report_date,
):

    stamp = datetime.now(timezone.utc).strftime(
        "%Y%m%dT%H%M%S"
    )

    batch_id = (
        f"{stamp}_{uuid4().hex[:8]}"
    )

    directory = (
        Path(archive_dir)
        / report_date
        / batch_id
    )

    directory.mkdir(
        parents=True,
        exist_ok=False,
    )

    return directory


def copy_verified(source, destination, expected_hash):

    if file_hash(source) != expected_hash:

        raise BatchProcessingError(
            "Source changed before archiving."
        )

    shutil.copy2(source, destination)

    if file_hash(destination) != expected_hash:

        raise BatchProcessingError(
            "Archived file integrity check failed."
        )

    if file_hash(source) != expected_hash:

        raise BatchProcessingError(
            "Source changed during archiving."
        )

    return destination


def process_batch(
    report_date,
    incoming_dir=INCOMING_DIR,
    archive_dir=ARCHIVE_DIR,
    keep_incoming=False,
    require_confirmation=False,
    *,
    expected_daily_history=None,
):

    financial_review = review_enabled()

    distribution_approved = (
        financial_review
        and financial_generation_distribution_enabled()
        and require_confirmation is True
        and expected_daily_history is not None
        and expected_daily_history.get(
            "historical_validation_passed"
        ) is True
    )

    if expected_daily_history is not None:
        if (
            not financial_review
            or not require_confirmation
            or os.getenv("INFINITE_DAILY_IMPORT_ENABLED") != "true"
        ):
            raise BatchProcessingError(
                "Daily import requires confirmed financial review mode."
            )

    detected = scan_incoming(incoming_dir)

    sales_path, returns_path = select_dump_pair(
        detected
    )

    confirmation = None
    confirmation_hash = None

    marker = Path(incoming_dir) / READY_FILENAME

    if require_confirmation:

        confirmation_hash = file_hash(marker)

        confirmation = validate_confirmation(
            incoming_dir,
            (sales_path, returns_path),
            report_date,
        )

        if file_hash(marker) != confirmation_hash:

            raise BatchProcessingError(
                "Confirmation changed during validation."
            )

    with closing(connect_database()) as conn:

        validation_options = {}

        if expected_daily_history is not None:
            conn.execute("BEGIN")
            validation_options = {
                "expected_daily_history": expected_daily_history,
                "archive_dir": archive_dir,
            }

        validation = validate_dump_pair(
            sales_path,
            returns_path,
            report_date,
            conn,
            **validation_options,
        )

    if confirmation is not None:

        for kind in ("sales", "returns"):

            expected = confirmation["files"][kind]["sha256"]

            actual = validation[f"{kind}_sha256"]

            if actual != expected:

                raise BatchProcessingError(
                    f"{kind}: confirmed fingerprint mismatch."
                )

    batch_dir = create_batch_directory(
        archive_dir,
        validation["report_date"],
    )

    manifest_path = batch_dir / "manifest.json"

    manifest = {
        "schema_version": 1,
        "batch_id": batch_dir.name,
        "started_at_utc": utc_now(),
        "report_date": validation["report_date"],
        "status": "PROCESSING",
        "report_status": "DEVELOPMENT ONLY",
        "original_files": {
            "sales": sales_path.name,
            "returns": returns_path.name,
        },
        "validation": validation,
        "confirmation_required": require_confirmation,
        "batch_confirmation": confirmation,
        "confirmation_sha256": confirmation_hash,
        "confirmation_cleanup": "NOT_REQUIRED",
        "run_id": None,
        "database_status": None,
        "reports": [],
        "incoming_cleanup": "PENDING",
        "source_completeness_verified": False,
        "export_captured_at": None,
    }

    if financial_review:
        manifest["financial_review_only"] = True
        manifest["financial_distribution_approved"] = False
        manifest["financial_basis"] = "VAT_EXCLUSIVE_PROVISIONAL_BILL_POLICY"
    save_manifest(manifest_path, manifest)

    try:

        archived_sales = copy_verified(
            sales_path,
            batch_dir / "sales.xlsx",
            validation["sales_sha256"],
        )

        archived_returns = copy_verified(
            returns_path,
            batch_dir / "returns.xlsx",
            validation["returns_sha256"],
        )

        archived_mapping = copy_verified(
            CONFIG_PATH,
            batch_dir / "business_mapping.json",
            validation["mapping_sha256"],
        )

        print("\n=== BATCH ARCHIVE ===")

        print("Original files archived: PASSED")
        print("File integrity: PASSED")

        if confirmation is not None:

            copy_verified(
                marker,
                batch_dir / READY_FILENAME,
                confirmation_hash,
            )

            print("Batch confirmation archive: PASSED")

        if financial_review:
            require_sales_source(archived_sales)

        result = load_database(
            sales_path=archived_sales,
            returns_path=archived_returns,
            mapping_path=archived_mapping,
        )

        run_id = result["run_id"]

        manifest["run_id"] = run_id
        manifest["database_status"] = result["status"]

        manifest["sales_rows"] = result["sales_rows"]
        manifest["returns_rows"] = result["returns_rows"]

        save_manifest(manifest_path, manifest)

        if file_hash(CONFIG_PATH) != (
            validation["mapping_sha256"]
        ):

            raise BatchProcessingError(
                "Active mapping configuration changed."
            )

        if validation["duplicate"]:

            if run_id != validation["existing_run_id"]:

                raise BatchProcessingError(
                    "Duplicate snapshot ID mismatch."
                )

        print("\n=== DATABASE PROCESSING ===")

        print("Snapshot ID:", run_id)
        print("Database status:", result["status"])

        report_archive = batch_dir / "reports"
        report_archive.mkdir(exist_ok=False)

        if financial_review:
            with closing(connect_database()) as original:
                original.execute("PRAGMA query_only = ON")
                original.execute("BEGIN")
                review_options = {}

                daily_history = validation.get("daily_history")

                if daily_history is not None:
                    historical = daily_history.get(
                        "historical_snapshot"
                    )

                    if historical is not None:
                        review_options = {
                            "historical_snapshot": historical,
                            "archive_dir": archive_dir,
                        }

                report_paths = generate_batch_review(
                    original, run_id, validation["report_date"],
                    (archived_sales, archived_returns, archived_mapping),
                    report_archive,
                    approved=distribution_approved,
                    **review_options,
                )
            if distribution_approved:
                print("APPROVED INTERNAL FINANCIAL REPORT")
            else:
                print("FINANCIAL REVIEW ONLY: VAT-exclusive revenue, provisional bills and ATV.")
        else:
            # Preserve the existing legacy generation path.
            generate_reports(run_id, validation["report_date"])
            image_path = generate_image(run_id, validation["report_date"])
            prefix = (
                f"daily_update_"
                f"{validation['report_date']}"
                f"_run_{run_id}"
            )
            report_paths = [
                ROOT / "output/reports" / f"{prefix}.xlsx",
                ROOT / "output/reports" / f"{prefix}_values.xlsx",
                Path(image_path),
            ]

        for path in report_paths:

            if not path.is_file():

                raise BatchProcessingError(
                    "Expected report was not generated."
                )

            digest = file_hash(path)

            if financial_review:
                if path.parent.resolve() != report_archive.resolve():
                    raise BatchProcessingError("Invalid financial review output directory.")
                archived_report = path
            else:
                archived_report = copy_verified(
                    path,
                    report_archive / path.name,
                    digest,
                )

            manifest["reports"].append({
                "filename": path.name,
                "archived_path": str(
                    archived_report.relative_to(batch_dir)
                ),
                "size_bytes": path.stat().st_size,
                "sha256": digest,
            })

        if financial_review and distribution_approved:

            manifest["financial_review_only"] = False
            manifest["financial_distribution_approved"] = True
            manifest["report_status"] = "APPROVED FOR INTERNAL DISTRIBUTION"

        manifest["status"] = "COMPLETED"

        manifest["completed_at_utc"] = utc_now()

        # Record success before incoming-file cleanup.
        save_manifest(manifest_path, manifest)

    except Exception as error:

        manifest["status"] = "FAILED"

        manifest["failed_at_utc"] = utc_now()

        manifest["error_type"] = type(error).__name__

        save_manifest(manifest_path, manifest)

        raise

    if keep_incoming:

        manifest["incoming_cleanup"] = "RETAINED"

    else:

        cleanup = []

        for source, expected in [
            (
                sales_path,
                validation["sales_sha256"],
            ),
            (
                returns_path,
                validation["returns_sha256"],
            ),
        ]:

            try:

                if not source.exists():

                    cleanup.append("MISSING")

                elif file_hash(source) != expected:

                    cleanup.append("CHANGED_RETAINED")

                else:

                    source.unlink()
                    cleanup.append("REMOVED")

            except OSError:

                cleanup.append("RETAINED_FILE_ACCESS")

        manifest["incoming_cleanup"] = (
            "COMPLETED"
            if cleanup == ["REMOVED", "REMOVED"]
            else "REVIEW_REQUIRED"
        )

        manifest["cleanup_details"] = cleanup

    save_manifest(manifest_path, manifest)

    if confirmation is not None:

        if keep_incoming:

            manifest["confirmation_cleanup"] = "RETAINED"

        elif manifest["incoming_cleanup"] != "COMPLETED":

            manifest["confirmation_cleanup"] = "REVIEW_REQUIRED"

        else:

            try:

                if (
                    marker.is_file()
                    and file_hash(marker) == confirmation_hash
                ):

                    marker.unlink()

                    manifest["confirmation_cleanup"] = "COMPLETED"

                else:

                    manifest["confirmation_cleanup"] = "REVIEW_REQUIRED"

            except OSError:

                manifest["confirmation_cleanup"] = "REVIEW_REQUIRED"

        save_manifest(manifest_path, manifest)

    print("\n=== AUTOMATED BATCH SUMMARY ===")

    print(
        "Confirmation required:",
        require_confirmation,
    )

    print(
        "Confirmation cleanup:",
        manifest["confirmation_cleanup"],
    )

    print("Batch ID:", manifest["batch_id"])
    print("Snapshot ID:", run_id)
    print("Database status:", result["status"])

    print("Sales rows:", result["sales_rows"])
    print("Returns rows:", result["returns_rows"])

    print("Original file archive: PASSED")
    print("Excel reports: 2")
    print("PNG reports: 1")
    print("Archived reports: 3")
    print("Manifest: SAVED")

    print(
        "Incoming cleanup:",
        manifest["incoming_cleanup"],
    )

    for warning in validation["warnings"]:

        print("WARNING:", warning)

    print("Google Sheets publishing: DISABLED")
    print("WhatsApp delivery: DISABLED")
    print("Export completeness: NOT VERIFIED")
    print("Report status:", manifest["report_status"])

    print("\nBATCH PROCESSING: SUCCESSFUL")

    return manifest


def main():

    parser = argparse.ArgumentParser(
        description="Process incoming SOP dump pairs."
    )

    parser.add_argument(
        "--date",
        required=True,
    )

    parser.add_argument(
        "--keep-incoming",
        action="store_true",
    )

    parser.add_argument(
        "--require-confirmation",
        action="store_true",
        help="Require a confirmed incoming batch.",
    )

    args = parser.parse_args()

    LOCK_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    try:

        lock = LOCK_PATH.open(
            "x",
            encoding="utf-8",
        )

    except FileExistsError:

        raise BatchProcessingError(
            "Batch lock exists. Check whether another "
            "processing job is running."
        )

    try:

        with lock:

            lock.write(str(os.getpid()))

        process_batch(
            args.date,
            keep_incoming=args.keep_incoming,
            require_confirmation=args.require_confirmation,
        )

    finally:

        LOCK_PATH.unlink(missing_ok=True)


if __name__ == "__main__":

    main()
