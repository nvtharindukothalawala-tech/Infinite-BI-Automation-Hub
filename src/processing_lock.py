"""Shared exclusive lock for batch report execution."""

import json
import os

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]

LOCK_PATH = ROOT / "data" / "batch_processing.lock"


class ProcessingLockError(ValueError):
    """Raised when another processing operation owns the lock."""


@contextmanager
def processing_lock(lock_path=LOCK_PATH):

    path = Path(lock_path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    owner = {
        "pid": os.getpid(),
        "lock_id": uuid4().hex,
        "created_at_utc": datetime.now(
            timezone.utc
        ).isoformat(),
    }

    try:

        handle = path.open(
            "x",
            encoding="utf-8",
        )

    except FileExistsError as error:

        raise ProcessingLockError(
            "Another batch is processing or a stale lock requires review."
        ) from error

    try:

        with handle:

            json.dump(owner, handle)

            handle.flush()

            os.fsync(handle.fileno())

    except Exception:

        path.unlink(missing_ok=True)

        raise

    try:

        yield owner

    finally:

        try:

            current = json.loads(
                path.read_text(encoding="utf-8")
            )

            if current == owner:

                path.unlink()

        except (
            OSError,
            ValueError,
        ):

            # Do not remove an unverified lock.
            pass
