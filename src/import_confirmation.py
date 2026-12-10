"""Persistent validation and confirmation for import sessions."""

import json
import os

from pathlib import Path
from datetime import datetime, timezone, timedelta
from contextlib import contextmanager
from uuid import uuid4

from src.import_storage import (
    IMPORTS_DIR,
    load_session,
    get_session_directory,
)

from src.import_validation import (
    validate_import,
    fingerprint,
)

from src.mapping import CONFIG_PATH


SESSION_LIFETIME = timedelta(hours=24)


class ImportConfirmationError(ValueError):
    """Raised when import confirmation cannot proceed."""


def utc_now():

    return datetime.now(timezone.utc)


def save_json_atomic(path, payload):

    path = Path(path)

    temporary = path.with_name(
        path.name + "." + uuid4().hex + ".tmp"
    )

    try:

        temporary.write_text(
            json.dumps(payload, indent=4),
            encoding="utf-8",
        )

        os.replace(temporary, path)

    finally:

        temporary.unlink(missing_ok=True)


@contextmanager
def session_lock(directory):

    lock_path = Path(directory) / "session.lock"

    try:

        lock = lock_path.open("x", encoding="utf-8")

    except FileExistsError as error:

        raise ImportConfirmationError(
            "Import session is busy."
        ) from error

    try:

        with lock:
            lock.write(str(os.getpid()))

        yield

    finally:

        lock_path.unlink(missing_ok=True)


def check_session_age(metadata):

    created = datetime.fromisoformat(
        metadata["created_at_utc"]
    )

    if created.tzinfo is None:

        raise ImportConfirmationError(
            "Invalid session timestamp."
        )

    age = utc_now() - created

    if age < timedelta(0):

        raise ImportConfirmationError(
            "Invalid session creation time."
        )

    if age >= SESSION_LIFETIME:

        raise ImportConfirmationError(
            "Import session expired. Upload files again."
        )


def get_fingerprints(directory, mapping_path):

    return {
        "sales": fingerprint(directory / "sales.xlsx"),
        "returns": fingerprint(directory / "returns.xlsx"),
        "mapping": fingerprint(mapping_path),
    }


def read_record(path):

    path = Path(path)

    if path.is_symlink() or not path.is_file():

        raise ImportConfirmationError(
            "Required import record unavailable."
        )

    return json.loads(
        path.read_text(encoding="utf-8")
    )


def ensure_not_processing(directory):

    if (directory / "processing.json").exists():

        raise ImportConfirmationError(
            "Processing session requires review."
        )


def persist_validation(
    session_id,
    report_date,
    imports_dir=IMPORTS_DIR,
    mapping_path=CONFIG_PATH,
):

    directory = get_session_directory(
        session_id,
        imports_dir,
    )

    with session_lock(directory):

        ensure_not_processing(directory)

        metadata = load_session(
            session_id,
            imports_dir,
        )

        check_session_age(metadata)

        # Invalidate old authorization before revalidation.

        (directory / "confirmation.json").unlink(
            missing_ok=True
        )

        (directory / "validation.json").unlink(
            missing_ok=True
        )

        result = validate_import(
            directory / "sales.xlsx",
            directory / "returns.xlsx",
            report_date,
            mapping_path=mapping_path,
        )

        for kind in ("sales", "returns"):

            if result["fingerprints"][kind] != (
                metadata["files"][kind]["sha256"]
            ):

                raise ImportConfirmationError(
                    "Uploaded file identity changed."
                )

        load_session(session_id, imports_dir)

        if get_fingerprints(
            directory,
            mapping_path,
        ) != result["fingerprints"]:

            raise ImportConfirmationError(
                "Validation inputs changed."
            )

        record = {
            "schema_version": 1,
            "session_id": session_id,
            "validation_id": uuid4().hex,
            "validated_at_utc": utc_now().isoformat(),
            "validation": result,
        }

        save_json_atomic(
            directory / "validation.json",
            record,
        )

        return record


def verify_validation(
    session_id,
    directory,
    mapping_path,
):

    record = read_record(
        directory / "validation.json"
    )

    if (
        record["schema_version"] != 1
        or record["session_id"] != session_id
    ):

        raise ImportConfirmationError(
            "Validation identity mismatch."
        )

    result = record["validation"]

    if (
        result["status"] != "VALIDATED"
        or result["financial_reconciliation"] is not True
        or result["mapping_issues"]
        or result["distribution_enabled"] is not False
    ):

        raise ImportConfirmationError(
            "Import validation requires review."
        )

    if get_fingerprints(
        directory,
        mapping_path,
    ) != result["fingerprints"]:

        raise ImportConfirmationError(
            "Sources or mapping changed. Revalidate."
        )

    if result.get("daily_history") is not None:

        current = validate_import(
            directory / "sales.xlsx",
            directory / "returns.xlsx",
            result["report_date"],
            mapping_path=mapping_path,
        )

        if (
            current["status"] != "VALIDATED"
            or current["financial_reconciliation"] is not True
            or current["fingerprints"] != result["fingerprints"]
            or current.get("daily_history") != result["daily_history"]
        ):
            raise ImportConfirmationError(
                "Historical import validation changed. Revalidate."
            )

    return record


def confirm_import(
    session_id,
    validation_id,
    report_date,
    confirmed,
    imports_dir=IMPORTS_DIR,
    mapping_path=CONFIG_PATH,
):

    if confirmed is not True:

        raise ImportConfirmationError(
            "Explicit confirmation is required."
        )

    directory = get_session_directory(
        session_id,
        imports_dir,
    )

    with session_lock(directory):

        ensure_not_processing(directory)

        metadata = load_session(
            session_id,
            imports_dir,
        )

        check_session_age(metadata)

        record = verify_validation(
            session_id,
            directory,
            mapping_path,
        )

        result = record["validation"]

        if record["validation_id"] != validation_id:

            raise ImportConfirmationError(
                "Validation version changed."
            )

        if result["report_date"] != report_date:

            raise ImportConfirmationError(
                "Reporting date changed. Revalidate."
            )

        confirmation = {
            "schema_version": 1,
            "session_id": session_id,
            "validation_id": validation_id,
            "report_date": report_date,
            "confirmed_at_utc": utc_now().isoformat(),
            "confirmation_type": "USER_CONFIRMED",
            "validation_sha256": fingerprint(
                directory / "validation.json"
            ),
            "fingerprints": result["fingerprints"],
            "source_completeness_verified": False,
            "distribution_enabled": False,
            "status": "CONFIRMED",
        }

        save_json_atomic(
            directory / "confirmation.json",
            confirmation,
        )

        return confirmation
