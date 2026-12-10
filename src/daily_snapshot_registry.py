"""Manage daily financial snapshot references."""

from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "database" / "daily_snapshot_schema.sql"


class DailySnapshotError(ValueError):
    """Raised when daily snapshot validation fails."""


def utc_now():
    return datetime.now(timezone.utc).isoformat(
        timespec="seconds"
    )


def initialize_registry(connection):
    connection.executescript(
        SCHEMA_PATH.read_text(encoding="utf-8-sig")
    )


def inspect_snapshot(connection, business_date, run_id):

    business_date = date.fromisoformat(
        business_date
    ).isoformat()

    run = connection.execute(
        """
        SELECT mapping_sha256,
               sales_row_count,
               returns_row_count
        FROM pipeline_runs
        WHERE run_id = ?
        """,
        (run_id,),
    ).fetchone()

    if run is None:
        raise DailySnapshotError(
            "Snapshot does not exist."
        )

    for table, expected in (
        ("fact_sales", run[1]),
        ("fact_returns", run[2]),
    ):
        actual = connection.execute(
            f"SELECT COUNT(*) FROM {table} WHERE run_id = ?",
            (run_id,),
        ).fetchone()[0]

        if actual != expected:
            raise DailySnapshotError(
                "Snapshot row count mismatch."
            )

    sales = connection.execute(
        """
        SELECT COUNT(*),
               COALESCE(SUM(sales_amount_cents), 0),
               MAX(transaction_at)
        FROM fact_sales
        WHERE run_id = ? AND date_id = ?
        """,
        (run_id, business_date),
    ).fetchone()

    returns = connection.execute(
        """
        SELECT COUNT(*),
               COALESCE(SUM(return_amount_cents), 0)
        FROM fact_returns
        WHERE run_id = ? AND date_id = ?
        """,
        (run_id, business_date),
    ).fetchone()

    if sales[0] == 0:
        raise DailySnapshotError(
            "Selected snapshot has no sales coverage "
            "for the requested date."
        )

    return {
        "business_date": business_date,
        "run_id": run_id,
        "mapping_sha256": run[0],
        "sales_rows": sales[0],
        "returns_rows": returns[0],
        "sales_cents": sales[1],
        "returns_cents": returns[1],
        "revenue_cents": sales[1] - returns[1],
        "latest_transaction": sales[2],
        "source_completeness_verified": False,
    }


def list_candidates(connection, business_date):

    business_date = date.fromisoformat(
        business_date
    ).isoformat()

    run_ids = connection.execute(
        """
        SELECT DISTINCT run_id
        FROM fact_sales
        WHERE date_id = ?
        ORDER BY run_id DESC
        """,
        (business_date,),
    ).fetchall()

    return [
        inspect_snapshot(connection, business_date, row[0])
        for row in run_ids
    ]


def register_provisional(connection, business_date, run_id):

    if connection.in_transaction:
        raise DailySnapshotError(
            "Registry update requires a separate transaction."
        )

    with connection:
        connection.execute("BEGIN IMMEDIATE")

        info = inspect_snapshot(
            connection, business_date, run_id
        )

        existing = connection.execute(
            """
            SELECT status
            FROM daily_snapshot_registry
            WHERE business_date = ?
            """,
            (info["business_date"],),
        ).fetchone()

        if existing and existing[0] == "CONFIRMED_CLOSING":
            raise DailySnapshotError(
                "Confirmed closing snapshot cannot be overwritten."
            )

        connection.execute(
            """
            INSERT INTO daily_snapshot_registry (
                business_date, run_id,
                sales_rows, returns_rows,
                status, mapping_sha256,
                confirmed_at_utc, updated_at_utc
            )
            VALUES (?, ?, ?, ?, 'PROVISIONAL', ?, NULL, ?)
            ON CONFLICT(business_date) DO UPDATE SET
                run_id = excluded.run_id,
                sales_rows = excluded.sales_rows,
                returns_rows = excluded.returns_rows,
                mapping_sha256 = excluded.mapping_sha256,
                updated_at_utc = excluded.updated_at_utc
            """,
            (
                info["business_date"],
                run_id,
                info["sales_rows"],
                info["returns_rows"],
                info["mapping_sha256"],
                utc_now(),
            ),
        )

    return info


def get_confirmed_snapshot(
    connection, business_date, mapping_sha256
):

    business_date = date.fromisoformat(
        business_date
    ).isoformat()

    row = connection.execute(
        """
        SELECT run_id, sales_rows, returns_rows,
               mapping_sha256
        FROM daily_snapshot_registry
        WHERE business_date = ?
          AND status = 'CONFIRMED_CLOSING'
        """,
        (business_date,),
    ).fetchone()

    if row is None:
        raise DailySnapshotError(
            "No confirmed closing snapshot. "
            "A verified historical export is required."
        )

    info = inspect_snapshot(
        connection, business_date, row[0]
    )

    if row[3] != mapping_sha256 or row[3] != info["mapping_sha256"]:
        raise DailySnapshotError(
            "Historical mapping fingerprint mismatch."
        )

    if (row[1], row[2]) != (
        info["sales_rows"], info["returns_rows"]
    ):
        raise DailySnapshotError(
            "Historical snapshot coverage changed."
        )

    return info

def verify_snapshot_archive(
    connection, business_date, run_id, archive_dir
):
    """Verify archived source files without changing live data."""

    import json
    from src.database import file_hash
    from src.daily_financial_metrics import legacy_rows
    from src.database import load_database, connect_database
    from contextlib import closing
    import tempfile

    info = inspect_snapshot(
        connection, business_date, run_id
    )

    expected = connection.execute(
        """
        SELECT sales_sha256,
               returns_sha256,
               mapping_sha256
        FROM pipeline_runs
        WHERE run_id = ?
        """,
        (run_id,),
    ).fetchone()

    archive_dir = Path(archive_dir).resolve()

    for manifest_path in sorted(
        archive_dir.glob("*/*/manifest.json"),
        reverse=True,
    ):

        manifest = json.loads(
            manifest_path.read_text(
                encoding="utf-8-sig"
            )
        )

        if (
            manifest.get("run_id") != run_id
            or manifest.get("status") != "COMPLETED"
        ):
            continue

        paths = tuple(
            manifest_path.parent / name
            for name in (
                "sales.xlsx",
                "returns.xlsx",
                "business_mapping.json",
            )
        )

        if not all(
            p.is_file() and not p.is_symlink()
            for p in paths
        ):
            continue

        if tuple(map(file_hash, paths)) != tuple(expected):
            continue

        with tempfile.TemporaryDirectory(
            prefix="ibv_history_verify_"
        ) as tmp:

            target = Path(tmp) / "verify.db"

            result = load_database(
                database_path=target,
                sales_path=paths[0],
                returns_path=paths[1],
                mapping_path=paths[2],
            )

            replay_run = result["run_id"]

            with closing(connect_database(target)) as replay:

                replay.execute("PRAGMA query_only = ON")
                replay.execute("BEGIN")

                for table in (
                    "fact_sales",
                    "fact_returns",
                ):

                    if legacy_rows(
                        connection, run_id, table
                    ) != legacy_rows(
                        replay, replay_run, table
                    ):
                        raise DailySnapshotError(
                            "Historical archive replay mismatch."
                        )

            if tuple(map(file_hash, paths)) != tuple(expected):
                raise DailySnapshotError(
                    "Archive changed during verification."
                )

        return {
            **info,
            "batch_id": manifest_path.parent.name,
            "archive_integrity_verified": True,
            "transaction_replay_verified": True,
            "source_completeness_verified": False,
        }

    raise DailySnapshotError(
        "No completed archive matches snapshot fingerprints."
    )

def confirm_closing_snapshot(
    connection,
    business_date,
    run_id,
    archive_dir,
    *,
    source_confirmed=False,
):
    """Confirm a verified historical snapshot after explicit user approval."""

    from datetime import timedelta

    business_date = date.fromisoformat(
        business_date
    ).isoformat()

    sri_lanka_today = datetime.now(
        timezone(timedelta(hours=5, minutes=30))
    ).date()

    if date.fromisoformat(business_date) >= sri_lanka_today:
        raise DailySnapshotError(
            "Only completed business dates can be confirmed."
        )

    if source_confirmed is not True:
        raise DailySnapshotError(
            "Explicit closing source confirmation is required."
        )

    if connection.in_transaction:
        raise DailySnapshotError(
            "Closing confirmation requires a separate transaction."
        )

    with connection:

        connection.execute("BEGIN IMMEDIATE")

        existing = connection.execute(
            """
            SELECT run_id, status
            FROM daily_snapshot_registry
            WHERE business_date = ?
            """,
            (business_date,),
        ).fetchone()

        if existing and existing[1] == "CONFIRMED_CLOSING":
            raise DailySnapshotError(
                "A confirmed closing snapshot already exists."
            )

        info = verify_snapshot_archive(
            connection,
            business_date,
            run_id,
            archive_dir,
        )

        now = utc_now()

        connection.execute(
            """
            INSERT INTO daily_snapshot_registry (
                business_date,
                run_id,
                sales_rows,
                returns_rows,
                status,
                mapping_sha256,
                confirmed_at_utc,
                updated_at_utc
            )
            VALUES (?, ?, ?, ?, 'CONFIRMED_CLOSING', ?, ?, ?)

            ON CONFLICT(business_date) DO UPDATE SET
                run_id = excluded.run_id,
                sales_rows = excluded.sales_rows,
                returns_rows = excluded.returns_rows,
                status = excluded.status,
                mapping_sha256 = excluded.mapping_sha256,
                confirmed_at_utc = excluded.confirmed_at_utc,
                updated_at_utc = excluded.updated_at_utc
            """,
            (
                business_date,
                run_id,
                info["sales_rows"],
                info["returns_rows"],
                info["mapping_sha256"],
                now,
                now,
            ),
        )

    return {
        **info,
        "status": "CONFIRMED_CLOSING",
        "user_source_confirmed": True,
        "confirmed_at_utc": now,
    }
