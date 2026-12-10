import pandas as pd
import pytest

from src import daily_import_resolver as resolver
from src.daily_snapshot_registry import DailySnapshotError

DAY = "2026-12-10"
YESTERDAY = "2026-12-09"
HASH = "a" * 64


def resolve(sales_dates, returns_dates):

    sales = pd.DataFrame({
        "Date": pd.to_datetime(sales_dates)
    })

    returns = pd.DataFrame({
        "Return Date": pd.to_datetime(returns_dates)
    })

    return resolver.resolve_daily_import(
        None, sales, returns, DAY, HASH, "unused"
    )


def historical():
    return {
        "business_date": YESTERDAY,
        "run_id": 23,
        "mapping_sha256": HASH,
        "sales_rows": 100,
        "returns_rows": 5,
        "revenue_cents": 100000,
    }


def test_two_day_does_not_require_registry(monkeypatch):

    def unexpected(*args, **kwargs):
        pytest.fail("Registry should not be required.")

    monkeypatch.setattr(
        resolver, "get_confirmed_snapshot", unexpected
    )

    result = resolve([DAY, YESTERDAY], [DAY])

    assert result["import_mode"] == "TWO_DAY"
    assert result["historical_snapshot"] is None


def test_one_day_requires_confirmed_snapshot(monkeypatch):

    def reject(*args, **kwargs):
        raise DailySnapshotError(
            "No confirmed closing snapshot."
        )

    monkeypatch.setattr(
        resolver, "get_confirmed_snapshot", reject
    )

    with pytest.raises(
        DailySnapshotError,
        match="No confirmed closing snapshot",
    ):
        resolve([DAY], [])


def test_one_day_with_verified_history(monkeypatch):

    monkeypatch.setattr(
        resolver,
        "get_confirmed_snapshot",
        lambda *args: historical(),
    )

    monkeypatch.setattr(
        resolver,
        "verify_snapshot_archive",
        lambda *args: {
            **historical(),
            "archive_integrity_verified": True,
            "transaction_replay_verified": True,
        },
    )

    result = resolve([DAY], [DAY])

    assert result["import_mode"] == "ONE_DAY"
    assert result["historical_snapshot"]["run_id"] == 23
    assert result["historical_validation_passed"] is True


def test_changed_historical_snapshot_rejected(monkeypatch):

    monkeypatch.setattr(
        resolver,
        "get_confirmed_snapshot",
        lambda *args: historical(),
    )

    monkeypatch.setattr(
        resolver,
        "verify_snapshot_archive",
        lambda *args: {
            **historical(),
            "revenue_cents": 99999,
            "archive_integrity_verified": True,
            "transaction_replay_verified": True,
        },
    )

    with pytest.raises(
        DailySnapshotError,
        match="Historical snapshot changed",
    ):
        resolve([DAY], [])


def test_invalid_archive_rejected(monkeypatch):

    monkeypatch.setattr(
        resolver,
        "get_confirmed_snapshot",
        lambda *args: historical(),
    )

    monkeypatch.setattr(
        resolver,
        "verify_snapshot_archive",
        lambda *args: {
            **historical(),
            "archive_integrity_verified": False,
            "transaction_replay_verified": True,
        },
    )

    with pytest.raises(
        DailySnapshotError,
        match="Historical archive verification failed",
    ):
        resolve([DAY], [])
