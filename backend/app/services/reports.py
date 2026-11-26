"""Validated archived report access service."""

import hashlib

from pathlib import Path
from urllib.parse import urlencode

from src.report_selector import (
    select_latest_manifest,
    validate_archived_report,
)

from backend.app.schemas.reports import (
    ArchivedReportResponse,
)


class ArchivedReportError(Exception):
    pass


def get_report_context(report_date):

    manifest_path, manifest = select_latest_manifest(
        report_date.isoformat()
    )

    report = validate_archived_report(
        manifest_path,
        manifest,
    )

    return Path(manifest_path), manifest, report


def get_report_metadata(report_date):

    _, _, report = get_report_context(report_date)

    query = urlencode({
        "report_date": report_date.isoformat(),
        "batch_id": report["batch_id"],
    })

    return ArchivedReportResponse(
        **report,
        preview_url=(
            f"/api/reports/image?{query}"
        ),
        formula_download_url=(
            f"/api/reports/download?{query}&variant=formula"
        ),
        values_download_url=(
            f"/api/reports/download?{query}&variant=values"
        ),
    )


def get_report_file(
    report_date,
    variant,
    batch_id,
):

    manifest_path, manifest, report = (
        get_report_context(report_date)
    )

    if report["batch_id"] != batch_id:

        raise ArchivedReportError(
            "Report batch has changed."
        )

    run_id = report["run_id"]

    stem = (
        f"daily_update_{report_date.isoformat()}"
        f"_run_{run_id}"
    )

    filenames = {
        "image": f"{stem}.png",
        "formula": f"{stem}.xlsx",
        "values": f"{stem}_values.xlsx",
    }

    if variant not in filenames:

        raise ArchivedReportError(
            "Invalid report variant."
        )

    expected_name = filenames[variant]

    matches = [
        item
        for item in manifest["reports"]
        if item["filename"] == expected_name
    ]

    if len(matches) != 1:

        raise ArchivedReportError(
            "Report manifest entry is invalid."
        )

    entry = matches[0]

    archive_root = manifest_path.parent.resolve()

    reports_dir = (
        archive_root / "reports"
    ).resolve()

    if reports_dir.parent != archive_root:

        raise ArchivedReportError(
            "Invalid report directory."
        )

    path = (
        archive_root / entry["archived_path"]
    ).resolve()

    expected_path = reports_dir / expected_name

    if path != expected_path:

        raise ArchivedReportError(
            "Invalid archived report path."
        )

    if not path.is_file():

        raise ArchivedReportError(
            "Archived report is missing."
        )

    content = path.read_bytes()

    if len(content) != entry["size_bytes"]:

        raise ArchivedReportError(
            "Report size verification failed."
        )

    actual_hash = hashlib.sha256(
        content
    ).hexdigest()

    if actual_hash != entry["sha256"]:

        raise ArchivedReportError(
            "Report integrity verification failed."
        )

    return {
        "filename": expected_name,
        "content": content,
        "sha256": actual_hash,
        "batch_id": report["batch_id"],
        "report_status": report["report_status"],
    }
