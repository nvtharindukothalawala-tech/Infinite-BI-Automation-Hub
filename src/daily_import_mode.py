"""Detect supported daily transaction import modes."""

from datetime import date, timedelta


ONE_DAY = "ONE_DAY"
TWO_DAY = "TWO_DAY"


class ImportModeError(ValueError):
    """Raised when transaction date coverage is invalid."""


def observed_dates(dataframe, column):

    if column not in dataframe.columns:
        raise ImportModeError(
            f"Required date column missing: {column}"
        )

    dates = dataframe[column].dt.date

    if dates.isna().any():
        raise ImportModeError(
            f"Invalid transaction dates in {column}."
        )

    return set(dates)


def detect_import_mode(sales, returns, report_date):

    today = date.fromisoformat(report_date)
    yesterday = today - timedelta(days=1)

    sales_dates = observed_dates(sales, "Date")
    return_dates = observed_dates(returns, "Return Date")

    if not sales_dates:
        raise ImportModeError(
            "Sales export is empty."
        )

    if sales_dates == {today}:
        mode = ONE_DAY
        allowed = {today}

    elif sales_dates == {yesterday, today}:
        mode = TWO_DAY
        allowed = {yesterday, today}

    else:
        raise ImportModeError(
            "Sales export must contain today only "
            "or today and yesterday."
        )

    if not return_dates.issubset(allowed):
        raise ImportModeError(
            "Returns dates do not match the supported "
            "sales import period."
        )

    return {
        "import_mode": mode,
        "report_date": today.isoformat(),
        "comparison_date": yesterday.isoformat(),
        "sales_dates": sorted(
            day.isoformat() for day in sales_dates
        ),
        "returns_dates": sorted(
            day.isoformat() for day in return_dates
        ),
        "historical_snapshot_required": mode == ONE_DAY,
        "source_completeness_verified": False,
    }
