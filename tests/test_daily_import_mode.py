import pandas as pd
import pytest

from src.daily_import_mode import (
    ONE_DAY,
    TWO_DAY,
    ImportModeError,
    detect_import_mode,
)

DAY = "2026-12-10"
YESTERDAY = "2026-12-09"


def detect(sales_dates, return_dates):

    sales = pd.DataFrame({
        "Date": pd.to_datetime(sales_dates)
    })

    returns = pd.DataFrame({
        "Return Date": pd.to_datetime(return_dates)
    })

    return detect_import_mode(sales, returns, DAY)


def test_one_day_import():
    result = detect([DAY], [DAY])
    assert result["import_mode"] == ONE_DAY
    assert result["historical_snapshot_required"] is True


def test_two_day_import():
    result = detect(
        [DAY, YESTERDAY],
        [DAY, YESTERDAY],
    )
    assert result["import_mode"] == TWO_DAY
    assert result["historical_snapshot_required"] is False


def test_empty_returns_allowed():
    result = detect([DAY], [])
    assert result["import_mode"] == ONE_DAY
    assert result["source_completeness_verified"] is False


def test_two_day_sales_with_today_returns():
    result = detect([DAY, YESTERDAY], [DAY])
    assert result["import_mode"] == TWO_DAY
    assert result["source_completeness_verified"] is False


def test_empty_sales_rejected():
    with pytest.raises(ImportModeError):
        detect([], [])


def test_yesterday_only_rejected():
    with pytest.raises(ImportModeError):
        detect([YESTERDAY], [])


def test_future_sales_rejected():
    with pytest.raises(ImportModeError):
        detect([DAY, "2026-12-11"], [])


def test_older_sales_rejected():
    with pytest.raises(ImportModeError):
        detect([DAY, "2026-12-08"], [])


def test_mixed_return_period_rejected():
    with pytest.raises(ImportModeError):
        detect([DAY], [YESTERDAY])


def test_invalid_sales_date_rejected():
    with pytest.raises(ImportModeError):
        detect([DAY, None], [])


def test_invalid_return_date_rejected():
    with pytest.raises(ImportModeError):
        detect([DAY], [None])
