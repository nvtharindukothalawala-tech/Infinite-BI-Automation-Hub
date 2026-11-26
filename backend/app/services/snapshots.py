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
