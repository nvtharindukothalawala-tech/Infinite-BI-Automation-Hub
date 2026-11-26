"""Response schemas for batch processing management."""

from datetime import date, datetime

from pydantic import BaseModel


class BatchReadinessResponse(BaseModel):

    report_date: date
    checked_at: datetime

    readiness_status: str
    ready: bool

    incoming_file_count: int
    confirmation_present: bool
    processing_lock_present: bool

    message: str

    batch_execution_enabled: bool = False
    distribution_enabled: bool = False


class BatchRecordResponse(BaseModel):

    batch_id: str
    report_date: date

    run_id: int | None = None

    status: str
    report_status: str | None = None

    started_at_utc: datetime
    completed_at_utc: datetime | None = None

    database_status: str | None = None

    source_completeness_verified: bool = False

    sales_rows: int | None = None
    returns_rows: int | None = None

    report_count: int = 0

    incoming_cleanup: str | None = None

    distribution_enabled: bool = False


class BatchHistoryResponse(BaseModel):

    total: int

    status_counts: dict[str, int]

    unreadable_manifest_count: int

    batches: list[BatchRecordResponse]

    batch_execution_enabled: bool = False
