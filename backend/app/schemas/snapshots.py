"""API response models for database snapshots."""

from datetime import datetime

from pydantic import BaseModel


class SnapshotResponse(BaseModel):

    run_id: int
    loaded_at_utc: datetime
    loaded_at_local: datetime
    sales_row_count: int
    returns_row_count: int


class SnapshotListResponse(BaseModel):

    total: int
    latest_run_id: int | None
    snapshots: list[SnapshotResponse]
