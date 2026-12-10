import pandas as pd
import pytest

from src.daily_returns_protection import (
    validate_historical_returns,
)
from src.daily_snapshot_registry import DailySnapshotError


DAY = "2026-12-08"


def returns(dates, amounts):
    return pd.DataFrame({
        "Return Date": pd.to_datetime(dates),
        "Sale Amount": amounts,
    })


def test_matching_historical_returns():

    result = validate_historical_returns(
        returns([DAY, DAY], [100, 200]),
        DAY,
        {"returns_rows": 2, "returns_cents": 30000},
    )

    assert result["checked"] is True
    assert result["returns_cents"] == 30000


def test_missing_historical_returns():

    with pytest.raises(
        DailySnapshotError,
        match="Historical returns differ",
    ):
        validate_historical_returns(
            returns(["2026-12-09"], [100]),
            DAY,
            {"returns_rows": 6, "returns_cents": 3643000},
        )


def test_changed_return_amount():

    with pytest.raises(DailySnapshotError):
        validate_historical_returns(
            returns([DAY], [200]),
            DAY,
            {"returns_rows": 1, "returns_cents": 10000},
        )


def test_confirmed_zero_returns():

    result = validate_historical_returns(
        returns([], []),
        DAY,
        {"returns_rows": 0, "returns_cents": 0},
    )

    assert result["checked"] is True


def test_no_confirmed_history():

    result = validate_historical_returns(
        returns([], []),
        DAY,
        None,
    )

    assert result["checked"] is False
    assert result["source_completeness_verified"] is False
