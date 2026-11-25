"""Explicit confirmation of incoming SOP dump batches."""

import argparse
import json
import os

from datetime import date, datetime, timezone
from pathlib import Path

from src.database import file_hash

from src.dump_detector import (
    INCOMING_DIR,
    scan_incoming,
    select_dump_pair,
)

from src.report_metadata import LOCAL_TIMEZONE


READY_FILENAME = "batch_ready.json"


class BatchReadyError(ValueError):
    """Raised when batch confirmation is invalid."""


def confirm_batch(
    directory=INCOMING_DIR,
    report_date=None,
):

    directory = Path(directory)

    if report_date is None:

        report_date = datetime.now(
            LOCAL_TIMEZONE
        ).date().isoformat()

    report_date = date.fromisoformat(
        report_date
    ).isoformat()

    detected = scan_incoming(directory)

    sales, returns = select_dump_pair(
        detected
    )

    confirmation = {
        "schema_version": 1,
        "report_date": report_date,
        "confirmed_at_utc": datetime.now(
            timezone.utc
        ).isoformat(timespec="seconds"),
        "confirmation_type": "USER_CONFIRMED",
        "source_completeness_verified": False,
        "files": {
            "sales": {
                "filename": sales.name,
                "sha256": file_hash(sales),
                "size_bytes": sales.stat().st_size,
            },
            "returns": {
                "filename": returns.name,
                "sha256": file_hash(returns),
                "size_bytes": returns.stat().st_size,
            },
        },
    }

    destination = directory / READY_FILENAME

    temporary = directory / (
        READY_FILENAME + ".tmp"
    )

    temporary.write_text(
        json.dumps(
            confirmation,
            indent=4,
        ),
        encoding="utf-8",
    )

    os.replace(
        temporary,
        destination,
    )

    return confirmation


def validate_confirmation(
    directory,
    pair,
    report_date,
):

    directory = Path(directory)

    marker = directory / READY_FILENAME

    if not marker.is_file():

        raise BatchReadyError(
            "Batch confirmation is missing."
        )

    try:

        confirmation = json.loads(
            marker.read_text(
                encoding="utf-8"
            )
        )

        if confirmation["schema_version"] != 1:

            raise BatchReadyError(
                "Unsupported confirmation version."
            )

        if confirmation["report_date"] != report_date:

            raise BatchReadyError(
                "Confirmed report date does not match."
            )

        if confirmation["confirmation_type"] != "USER_CONFIRMED":

            raise BatchReadyError(
                "Invalid confirmation type."
            )

        for kind, path in zip(
            ("sales", "returns"),
            pair,
            strict=True,
        ):

            path = Path(path)

            expected = confirmation["files"][kind]

            if path.parent.resolve() != directory.resolve():

                raise BatchReadyError(
                    f"{kind}: incorrect directory."
                )

            if path.name != expected["filename"]:

                raise BatchReadyError(
                    f"{kind}: filename changed."
                )

            if path.stat().st_size != expected["size_bytes"]:

                raise BatchReadyError(
                    f"{kind}: file size changed."
                )

            if file_hash(path) != expected["sha256"]:

                raise BatchReadyError(
                    f"{kind}: file content changed."
                )

    except (
        KeyError,
        TypeError,
        OSError,
        json.JSONDecodeError,
    ) as error:

        raise BatchReadyError(
            "Invalid batch confirmation."
        ) from error

    return confirmation


def main():

    parser = argparse.ArgumentParser(
        description="Confirm an incoming SOP batch."
    )

    parser.add_argument("--date")

    parser.add_argument(
        "--confirm",
        action="store_true",
        required=True,
        help="Confirm that both files belong to the intended batch.",
    )

    args = parser.parse_args()

    confirmation = confirm_batch(
        report_date=args.date,
    )

    print("\n=== BATCH CONFIRMATION ===")

    print(
        "Report date:",
        confirmation["report_date"],
    )

    print("Sales file: CONFIRMED")
    print("Returns file: CONFIRMED")
    print("File fingerprints: RECORDED")
    print("Confirmation type: USER_CONFIRMED")
    print("Export completeness: NOT VERIFIED")
    print("Confirmation file: batch_ready.json")

    print("\nBATCH CONFIRMATION: SUCCESSFUL")


if __name__ == "__main__":

    main()
