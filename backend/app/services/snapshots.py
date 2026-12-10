"""Read-only database snapshot service."""

from datetime import datetime

from backend.app.config import LOCAL_TIMEZONE

from backend.app.dependencies.database import (
    read_only_database,
)

from backend.app.schemas.snapshots import (
    SnapshotResponse,
    SnapshotListResponse,
)


SNAPSHOT_COLUMNS = """
    run_id,
    loaded_at_utc,
    sales_row_count,
    returns_row_count
"""


def serialize_snapshot(row):

    loaded = datetime.fromisoformat(
        row["loaded_at_utc"]
    )

    if loaded.utcoffset() is None:

        raise ValueError(
            "Snapshot timestamp has no timezone."
        )

    return SnapshotResponse(
        run_id=row["run_id"],
        loaded_at_utc=loaded,
        loaded_at_local=loaded.astimezone(
            LOCAL_TIMEZONE
        ),
        sales_row_count=row["sales_row_count"],
        returns_row_count=row["returns_row_count"],
    )


def list_snapshots():

    with read_only_database() as connection:

        rows = connection.execute(
            f"""
            SELECT {SNAPSHOT_COLUMNS}
            FROM pipeline_runs
            ORDER BY run_id DESC
            """
        ).fetchall()

    snapshots = [
        serialize_snapshot(row)
        for row in rows
    ]

    return SnapshotListResponse(
        total=len(snapshots),
        latest_run_id=(
            snapshots[0].run_id
            if snapshots else None
        ),
        snapshots=snapshots,
    )


def get_latest_snapshot():

    with read_only_database() as connection:

        row = connection.execute(
            f"""
            SELECT {SNAPSHOT_COLUMNS}
            FROM pipeline_runs
            ORDER BY run_id DESC
            LIMIT 1
            """
        ).fetchone()

    if row is None:
        return None

    return serialize_snapshot(row)


def get_snapshot(run_id):

    with read_only_database() as connection:

        row = connection.execute(
            f"""
            SELECT {SNAPSHOT_COLUMNS}
            FROM pipeline_runs
            WHERE run_id = ?
            """,
            (run_id,),
        ).fetchone()

    if row is None:
        return None

    return serialize_snapshot(row)


# Daily historical closing management

from src.daily_snapshot_registry import list_candidates

from backend.app.schemas.snapshots import (
    DailySnapshotCandidateResponse,
)


def list_daily_snapshot_candidates(business_date):

    with read_only_database() as connection:

        connection.execute("BEGIN")

        candidates = list_candidates(
            connection,
            business_date,
        )

        registry = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name = 'daily_snapshot_registry'
            """
        ).fetchone()

        registered = None

        if registry is not None:

            registered = connection.execute(
                """
                SELECT run_id, status
                FROM daily_snapshot_registry
                WHERE business_date = ?
                """,
                (business_date,),
            ).fetchone()

        confirmed_run_id = None

        if (
            registered is not None
            and registered["status"] == "CONFIRMED_CLOSING"
        ):
            confirmed_run_id = registered["run_id"]

        for candidate in candidates:

            candidate["status"] = "UNCONFIRMED"

            if (
                registered is not None
                and candidate["run_id"] == registered["run_id"]
            ):
                candidate["status"] = registered["status"]

        return DailySnapshotCandidateResponse(
            business_date=business_date,
            registry_initialized=registry is not None,
            confirmed_run_id=confirmed_run_id,
            total=len(candidates),
            candidates=candidates,
            source_completeness_verified=False,
            distribution_enabled=False,
        )

from src.daily_snapshot_registry import verify_snapshot_archive
from src.daily_history_validation import ARCHIVE_DIR

from backend.app.schemas.snapshots import (
    DailySnapshotVerificationResponse,
)


def verify_daily_snapshot(business_date, run_id):

    with read_only_database() as connection:

        connection.execute("BEGIN")

        result = verify_snapshot_archive(
            connection,
            business_date,
            run_id,
            ARCHIVE_DIR,
        )

        return DailySnapshotVerificationResponse(
            **result,
            distribution_enabled=False,
        )

from contextlib import closing

from src.database import DATABASE_PATH, connect_database

from src.daily_snapshot_registry import (
    DailySnapshotError,
    confirm_closing_snapshot,
)

from backend.app.schemas.snapshots import (
    DailyClosingConfirmationResponse,
)


def confirm_daily_closing(
    business_date,
    run_id,
    source_confirmed,
):

    if source_confirmed is not True:
        raise DailySnapshotError(
            "Explicit source confirmation is required."
        )

    if not DATABASE_PATH.is_file():
        raise FileNotFoundError(
            "Analytics database is unavailable."
        )

    with closing(connect_database(DATABASE_PATH)) as connection:

        registry = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name = 'daily_snapshot_registry'
            """
        ).fetchone()

        if registry is None:
            raise DailySnapshotError(
                "Historical snapshot registry is not initialized."
            )

        result = confirm_closing_snapshot(
            connection,
            business_date,
            run_id,
            ARCHIVE_DIR,
            source_confirmed=source_confirmed,
        )

        return DailyClosingConfirmationResponse(
            **result,
            distribution_enabled=False,
        )
