"""Batch readiness and archive monitoring service."""

import json

from collections import Counter
from datetime import datetime
from pathlib import Path

from backend.app.config import LOCAL_TIMEZONE

from backend.app.schemas.batches import (
    BatchReadinessResponse,
    BatchRecordResponse,
    BatchHistoryResponse,
)

from src.scheduler import (
    check_readiness,
    get_report_date,
    INCOMING_DIR,
    LOCK_PATH,
    READY_FILENAME,
)

from src.batch_processor import ARCHIVE_DIR


READINESS_MESSAGES = {
    "LOCKED":
        "Another batch may be processing.",

    "EMPTY":
        "Waiting for sales and returns files.",

    "WAITING_UNSTABLE":
        "Incoming files are not stable yet.",

    "REVIEW_REQUIRED":
        "Incoming files require manual review.",

    "WAITING_FOR_PAIR":
        "A valid sales and returns pair is required.",

    "WAITING_FILE_AGE":
        "Waiting for the minimum file age.",

    "WAITING_CONFIRMATION":
        "Operator batch confirmation is required.",

    "INVALID_CONFIRMATION":
        "Batch confirmation must be reviewed.",

    "READY":
        "Batch is ready for controlled processing.",

    "DIRECTORY_UNAVAILABLE":
        "Incoming directory is unavailable.",
}


def get_batch_readiness():

    directory = Path(INCOMING_DIR)

    lock_present = Path(LOCK_PATH).exists()

    if lock_present:

        status = "LOCKED"

    elif not directory.is_dir():

        status = "DIRECTORY_UNAVAILABLE"

    else:

        status, _ = check_readiness(
            incoming_dir=directory,
            lock_path=LOCK_PATH,
        )

    files = []

    if directory.is_dir():

        files = [
            path
            for path in directory.iterdir()
            if path.is_file()
            and path.suffix.lower() == ".xlsx"
            and not path.name.startswith("~$")
        ]

    return BatchReadinessResponse(
        report_date=get_report_date(),

        checked_at=datetime.now(
            LOCAL_TIMEZONE
        ),

        readiness_status=status,

        ready=status == "READY",

        incoming_file_count=len(files),

        confirmation_present=(
            directory / READY_FILENAME
        ).is_file(),

        processing_lock_present=Path(
            LOCK_PATH
        ).exists(),

        message=READINESS_MESSAGES.get(
            status,
            "Manual review required.",
        ),
    )


def serialize_manifest(manifest):

    if manifest.get("schema_version") != 1:

        raise ValueError(
            "Unsupported manifest schema."
        )

    reports = manifest.get("reports", [])

    if not isinstance(reports, list):

        raise ValueError(
            "Invalid manifest reports structure."
        )

    record = BatchRecordResponse(
        batch_id=manifest["batch_id"],

        report_date=manifest["report_date"],

        run_id=manifest.get("run_id"),

        status=manifest["status"],

        report_status=manifest.get(
            "report_status"
        ),

        started_at_utc=manifest[
            "started_at_utc"
        ],

        completed_at_utc=manifest.get(
            "completed_at_utc"
        ),

        database_status=manifest.get(
            "database_status"
        ),

        source_completeness_verified=(
            manifest.get(
                "source_completeness_verified",
                False,
            )
        ),

        sales_rows=manifest.get("sales_rows"),

        returns_rows=manifest.get("returns_rows"),

        report_count=len(reports),

        incoming_cleanup=manifest.get(
            "incoming_cleanup"
        ),
    )

    if record.started_at_utc.utcoffset() is None:

        raise ValueError(
            "Missing manifest timezone."
        )

    if record.completed_at_utc is not None:

        if (
            record.completed_at_utc.utcoffset()
            is None
        ):
            raise ValueError(
                "Missing completion timezone."
            )

        if (
            record.completed_at_utc
            < record.started_at_utc
        ):
            raise ValueError(
                "Invalid completion timestamp."
            )

    return record


def list_batch_history():

    archive = Path(ARCHIVE_DIR)

    if not archive.is_dir():

        raise FileNotFoundError(
            "Batch archive unavailable."
        )

    records = []
    unreadable = 0

    for path in archive.glob(
        "*/*/manifest.json"
    ):

        try:

            manifest = json.loads(
                path.read_text(
                    encoding="utf-8-sig"
                )
            )

            record = serialize_manifest(
                manifest
            )

            records.append(record)

        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
        ):

            unreadable += 1

    records.sort(
        key=lambda record: (
            record.started_at_utc,
            record.batch_id,
        ),
        reverse=True,
    )

    counts = Counter(
        record.status
        for record in records
    )

    return BatchHistoryResponse(
        total=len(records),
        status_counts=dict(counts),
        unreadable_manifest_count=unreadable,
        batches=records,
    )


def get_latest_batch():

    history = list_batch_history()

    if history.unreadable_manifest_count:

        raise ValueError(
            "Archive requires manual review."
        )

    if not history.batches:
        return None

    return history.batches[0]
