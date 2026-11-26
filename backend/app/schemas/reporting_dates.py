"""Reporting date availability response schemas."""

from datetime import date

from pydantic import BaseModel


class ReportingDateItem(BaseModel):

    report_date: date
    sales_rows: int
    returns_rows: int

    has_sales_records: bool
    has_return_records: bool

    previous_day_has_records: bool

    source_completeness_verified: bool = False


class ReportingDateListResponse(BaseModel):

    run_id: int
    total: int

    first_date: date | None
    latest_date: date | None

    dates: list[ReportingDateItem]

    source_completeness_verified: bool = False
