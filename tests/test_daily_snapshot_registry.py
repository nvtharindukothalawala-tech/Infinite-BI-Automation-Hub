from contextlib import closing

import pytest

from src.database import (
    connect_database,
    initialize_database,
)

from src.daily_snapshot_registry import (
    DailySnapshotError,
    initialize_registry,
    inspect_snapshot,
    list_candidates,
    register_provisional,
    get_confirmed_snapshot,
)


DAY = "2026-12-09"
MAPPING_HASH = "a" * 64


@pytest.fixture
def db(tmp_path):

    with closing(
        connect_database(tmp_path / "test.db")
    ) as conn:

        initialize_database(conn)
        initialize_registry(conn)

        conn.execute(
            "INSERT INTO dim_date VALUES (?, ?, ?, ?)",
            (DAY, 2026, 12, 9),
        )

        conn.execute(
            "INSERT INTO dim_reporting_entity VALUES (?, ?, ?, ?)",
            (1, "Test Outlet", "Fashion", "Fashion"),
        )

        for run_id, amount in (
            (1, 100000),
            (2, 120000),
        ):

            conn.execute(
                """
                INSERT INTO pipeline_runs
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    str(run_id) * 64,
                    "b" * 64,
                    MAPPING_HASH,
                    DAY,
                    1,
                    0,
                ),
            )

            conn.execute(
                """
                INSERT INTO fact_sales (
                    run_id, source_line_no,
                    entity_id, date_id,
                    bill_no, transaction_at,
                    source_location, product,
                    sold_qty, sales_amount_cents,
                    cost_amount_cents
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id, 1, 1, DAY,
                    "B001",
                    DAY + "T10:00:00",
                    "Outlet", "Product",
                    1, amount, 50000,
                ),
            )

        conn.commit()

        yield conn


def test_inspect_snapshot(db):

    result = inspect_snapshot(db, DAY, 1)

    assert result["sales_rows"] == 1
    assert result["returns_rows"] == 0
    assert result["revenue_cents"] == 100000
    assert result["source_completeness_verified"] is False


def test_missing_snapshot_rejected(db):

    with pytest.raises(DailySnapshotError):
        inspect_snapshot(db, DAY, 999)


def test_missing_date_rejected(db):

    with pytest.raises(DailySnapshotError):
        inspect_snapshot(db, "2026-12-10", 1)


def test_candidates_remain_separate(db):

    results = list_candidates(db, DAY)

    assert [r["run_id"] for r in results] == [2, 1]

    assert [
        r["revenue_cents"] for r in results
    ] == [120000, 100000]


def test_register_provisional(db):

    register_provisional(db, DAY, 1)

    row = db.execute(
        """
        SELECT run_id, status
        FROM daily_snapshot_registry
        WHERE business_date = ?
        """,
        (DAY,),
    ).fetchone()

    assert tuple(row) == (1, "PROVISIONAL")


def test_replace_provisional_without_duplicates(db):

    register_provisional(db, DAY, 1)
    register_provisional(db, DAY, 2)

    assert db.execute(
        "SELECT COUNT(*) FROM daily_snapshot_registry"
    ).fetchone()[0] == 1

    assert db.execute(
        "SELECT run_id FROM daily_snapshot_registry"
    ).fetchone()[0] == 2

    assert db.execute(
        "SELECT COUNT(*) FROM fact_sales"
    ).fetchone()[0] == 2


def test_provisional_cannot_be_used_as_closing(db):

    register_provisional(db, DAY, 1)

    with pytest.raises(
        DailySnapshotError,
        match="No confirmed closing snapshot",
    ):
        get_confirmed_snapshot(
            db, DAY, MAPPING_HASH
        )


def test_snapshot_row_count_mismatch(db):

    db.execute(
        "DELETE FROM fact_sales WHERE run_id = 1"
    )

    with pytest.raises(
        DailySnapshotError,
        match="Snapshot row count mismatch",
    ):
        inspect_snapshot(db, DAY, 1)


def test_confirmed_snapshot_cannot_be_overwritten(db):

    register_provisional(db, DAY, 1)

    # Simulate confirmed closing data in test DB only.
    with db:
        db.execute(
            """
            UPDATE daily_snapshot_registry
            SET status = 'CONFIRMED_CLOSING',
                confirmed_at_utc = ?
            WHERE business_date = ?
            """,
            (DAY + "T18:00:00+00:00", DAY),
        )

    with pytest.raises(
        DailySnapshotError,
        match="cannot be overwritten",
    ):
        register_provisional(db, DAY, 2)

    result = get_confirmed_snapshot(
        db, DAY, MAPPING_HASH
    )

    assert result["run_id"] == 1


def test_mapping_mismatch_rejected(db):

    register_provisional(db, DAY, 1)

    with db:
        db.execute(
            """
            UPDATE daily_snapshot_registry
            SET status = 'CONFIRMED_CLOSING',
                confirmed_at_utc = ?
            WHERE business_date = ?
            """,
            (DAY + "T18:00:00+00:00", DAY),
        )

    with pytest.raises(
        DailySnapshotError,
        match="mapping fingerprint mismatch",
    ):
        get_confirmed_snapshot(
            db, DAY, "c" * 64
        )

def test_closing_requires_explicit_confirmation(db):

    from src.daily_snapshot_registry import confirm_closing_snapshot

    with pytest.raises(
        DailySnapshotError,
        match="Explicit closing source confirmation",
    ):
        confirm_closing_snapshot(
            db, DAY, 1, "unused"
        )


def test_confirm_verified_closing(db, monkeypatch):

    import src.daily_snapshot_registry as registry

    def verified(connection, business_date, run_id, archive_dir):
        return {
            **inspect_snapshot(connection, business_date, run_id),
            "archive_integrity_verified": True,
            "transaction_replay_verified": True,
        }

    monkeypatch.setattr(
        registry, "verify_snapshot_archive", verified
    )

    register_provisional(db, DAY, 1)

    result = registry.confirm_closing_snapshot(
        db, DAY, 1, "unused",
        source_confirmed=True,
    )

    assert result["status"] == "CONFIRMED_CLOSING"

    assert get_confirmed_snapshot(
        db, DAY, MAPPING_HASH
    )["run_id"] == 1

    with pytest.raises(
        DailySnapshotError,
        match="already exists",
    ):
        registry.confirm_closing_snapshot(
            db, DAY, 2, "unused",
            source_confirmed=True,
        )


def test_failed_archive_verification_blocks_closing(
    db, monkeypatch
):

    import src.daily_snapshot_registry as registry

    def reject(*args, **kwargs):
        raise DailySnapshotError(
            "Archive integrity failed."
        )

    monkeypatch.setattr(
        registry, "verify_snapshot_archive", reject
    )

    register_provisional(db, DAY, 1)

    with pytest.raises(
        DailySnapshotError,
        match="Archive integrity failed",
    ):
        registry.confirm_closing_snapshot(
            db, DAY, 1, "unused",
            source_confirmed=True,
        )

    assert db.execute(
        "SELECT status FROM daily_snapshot_registry"
    ).fetchone()[0] == "PROVISIONAL"


def test_current_day_cannot_be_closed(db):

    from datetime import datetime, timezone, timedelta
    from src.daily_snapshot_registry import confirm_closing_snapshot

    today = datetime.now(
        timezone(timedelta(hours=5, minutes=30))
    ).date().isoformat()

    with pytest.raises(
        DailySnapshotError,
        match="Only completed business dates",
    ):
        confirm_closing_snapshot(
            db, today, 1, "unused",
            source_confirmed=True,
        )
