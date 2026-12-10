"""Read-only historical validation for daily Excel imports."""

import sqlite3

from contextlib import closing
from pathlib import Path

from src.database import DATABASE_PATH
from src.daily_import_mode import (
    ONE_DAY,
    detect_import_mode,
)
from src.daily_import_resolver import resolve_daily_import
from src.daily_snapshot_registry import DailySnapshotError


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE_DIR = ROOT / "data" / "archive"


def validate_daily_history(
    sales,
    returns,
    report_date,
    mapping_sha256,
    database_path=None,
    archive_dir=None,
):

    mode = detect_import_mode(
        sales, returns, report_date
    )

    path = Path(database_path or DATABASE_PATH)

    if not path.is_file() and mode["import_mode"] != ONE_DAY:
        return resolve_daily_import(
            None,
            sales,
            returns,
            report_date,
            mapping_sha256,
            archive_dir or ARCHIVE_DIR,
        )

    if not path.is_file():
        raise DailySnapshotError(
            "Historical database unavailable. "
            "Upload a two-day export."
        )

    with closing(sqlite3.connect(
        path.resolve().as_uri() + "?mode=ro",
        uri=True,
    )) as connection:

        connection.execute("PRAGMA query_only = ON")
        connection.execute("BEGIN")

        registry = connection.execute(
            """
            SELECT name FROM sqlite_master
            WHERE type = 'table'
              AND name = 'daily_snapshot_registry'
            """
        ).fetchone()

        if registry is None and mode["import_mode"] == ONE_DAY:
            raise DailySnapshotError(
                "Historical snapshot registry is not initialized. "
                "Upload a two-day export."
            )

        return resolve_daily_import(
            connection,
            sales,
            returns,
            report_date,
            mapping_sha256,
            archive_dir or ARCHIVE_DIR,
        )
