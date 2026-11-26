"""API response schemas for archived reports."""

from datetime import date, datetime
from pydantic import BaseModel


class ArchivedReportResponse(BaseModel):

    batch_id: str
    report_date: date
    run_id: int
    report_status: str
    completed_at_utc: datetime

    filename: str
    size_bytes: int
    width: int
    height: int
    sha256: str

    integrity_verified: bool
    batch_confirmed: bool
    source_completeness_verified: bool
    export_captured_at: str | None

    distribution_enabled: bool

    preview_url: str
    formula_download_url: str
    values_download_url: str
    file_access_requires_token: bool = True
