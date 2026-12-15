"""Controlled report execution for confirmed import sessions."""

import os

from datetime import datetime, timezone

from src.import_storage import (
    IMPORTS_DIR,
    load_session,
    get_session_directory,
)

from src.import_confirmation import (
    ImportConfirmationError,
    session_lock,
    check_session_age,
    verify_validation,
    read_record,
    save_json_atomic,
    get_fingerprints,
)

from src.import_validation import fingerprint

from src.processing_lock import (
    LOCK_PATH,
    processing_lock,
)

from src.mapping import CONFIG_PATH

from src.batch_ready import (
    confirm_batch,
    validate_confirmation,
)

from src.batch_processor import process_batch


class ImportExecutionError(ValueError):
    """Raised when import execution cannot proceed."""


def utc_now():

    return datetime.now(timezone.utc).isoformat()


def execute_import(
    session_id,
    validation_id,
    report_date,
    imports_dir=IMPORTS_DIR,
    lock_path=LOCK_PATH,
):

    if os.environ.get(
        "INFINITE_IMPORT_EXECUTION_ENABLED"
    ) != "true":

        raise ImportExecutionError(
            "Import execution is disabled."
        )

    directory = get_session_directory(
        session_id,
        imports_dir,
    )

    with processing_lock(lock_path):

        with session_lock(directory):

            metadata = load_session(
                session_id,
                imports_dir,
            )

            check_session_age(metadata)

            processing_path = (
                directory / "processing.json"
            )

            if processing_path.exists():

                raise ImportExecutionError(
                    "This session already has an execution record."
                )

            validation = verify_validation(
                session_id,
                directory,
                CONFIG_PATH,
            )

            confirmation = read_record(
                directory / "confirmation.json"
            )

            if (
                validation["validation_id"] != validation_id
                or confirmation["validation_id"] != validation_id
                or confirmation["session_id"] != session_id
                or confirmation["report_date"] != report_date
                or validation["validation"]["report_date"] != report_date
                or confirmation["status"] != "CONFIRMED"
                or confirmation["confirmation_type"] != "USER_CONFIRMED"
            ):

                raise ImportExecutionError(
                    "Confirmation identity mismatch."
                )

            if confirmation["validation_sha256"] != fingerprint(
                directory / "validation.json"
            ):

                raise ImportExecutionError(
                    "Validation record changed."
                )

            expected = validation["validation"]["fingerprints"]

            if confirmation["fingerprints"] != expected:

                raise ImportExecutionError(
                    "Confirmation fingerprints do not match."
                )

            if get_fingerprints(
                directory,
                CONFIG_PATH,
            ) != expected:

                raise ImportExecutionError(
                    "Sources changed. Revalidation required."
                )

            # Bridge the import confirmation to the
            # existing batch processor confirmation format.

            confirm_batch(
                directory=directory,
                report_date=report_date,
            )

            validate_confirmation(
                directory,
                (
                    directory / "sales.xlsx",
                    directory / "returns.xlsx",
                ),
                report_date,
            )

            if get_fingerprints(
                directory,
                CONFIG_PATH,
            ) != expected:

                raise ImportExecutionError(
                    "Source identity changed before execution."
                )

            state = {
                "schema_version": 1,
                "session_id": session_id,
                "validation_id": validation_id,
                "report_date": report_date,
                "status": "PROCESSING",
                "started_at_utc": utc_now(),
                "completed_at_utc": None,
                "batch_id": None,
                "run_id": None,
                "distribution_enabled": False,
                "source_completeness_verified": False,
            }

            save_json_atomic(
                processing_path,
                state,
            )

            try:

                batch_options = {}

                daily_history = validation["validation"].get(
                    "daily_history"
                )

                if daily_history is not None:
                    batch_options["expected_daily_history"] = daily_history

                manifest = process_batch(
                    report_date=report_date,
                    incoming_dir=directory,
                    keep_incoming=True,
                    require_confirmation=True,
                    **batch_options,
                )

                if manifest["status"] != "COMPLETED":

                    raise ImportExecutionError(
                        "Batch did not complete successfully."
                    )

                state.update({
                    "status": "COMPLETED",
                    "completed_at_utc": utc_now(),
                    "batch_id": manifest["batch_id"],
                    "run_id": manifest["run_id"],
                    "database_status": manifest["database_status"],
                    "sales_rows": manifest["sales_rows"],
                    "returns_rows": manifest["returns_rows"],
                    "report_count": len(manifest["reports"]),
                    "report_status": manifest["report_status"],
                })
                if "financial_review_only" in manifest:

                    from src.financial_distribution import (
                        financial_generation_batch_distribution_allowed,
                    )

                    allowed = financial_generation_batch_distribution_allowed(
                        manifest
                    )

                    state["financial_review_only"] = not allowed
                    state["financial_distribution_approved"] = allowed
                    state["distribution_enabled"] = allowed

                save_json_atomic(
                    processing_path,
                    state,
                )

                return state

            except Exception as error:

                state.update({
                    "status": "FAILED",
                    "failed_at_utc": utc_now(),
                    "error_type": type(error).__name__,
                })

                save_json_atomic(
                    processing_path,
                    state,
                )

                raise
