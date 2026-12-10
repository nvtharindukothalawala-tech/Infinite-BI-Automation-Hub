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


# Daily historical closing management

from typing import Literal


class DailySnapshotCandidate(BaseModel):

    business_date: str
    run_id: int
    mapping_sha256: str
    sales_rows: int
    returns_rows: int
    sales_cents: int
    returns_cents: int
    revenue_cents: int
    latest_transaction: str | None
    status: Literal[
        "UNCONFIRMED",
        "PROVISIONAL",
        "CONFIRMED_CLOSING",
    ]
    source_completeness_verified: Literal[False]


class DailySnapshotCandidateResponse(BaseModel):

    business_date: str
    registry_initialized: bool
    confirmed_run_id: int | None
    total: int
    candidates: list[DailySnapshotCandidate]
    source_completeness_verified: Literal[False]
    distribution_enabled: Literal[False]

class DailySnapshotVerificationResponse(BaseModel):

    business_date: str
    run_id: int
    batch_id: str
    mapping_sha256: str
    sales_rows: int
    returns_rows: int
    sales_cents: int
    returns_cents: int
    revenue_cents: int
    latest_transaction: str | None
    archive_integrity_verified: Literal[True]
    transaction_replay_verified: Literal[True]
    source_completeness_verified: Literal[False]
    distribution_enabled: Literal[False]

from pydantic import StrictBool, Field, ConfigDict


class DailyClosingConfirmationRequest(BaseModel):

    model_config = ConfigDict(extra="forbid")

    run_id: int = Field(strict=True, ge=1)
    source_confirmed: StrictBool


class DailyClosingConfirmationResponse(
    DailySnapshotVerificationResponse
):

    status: Literal["CONFIRMED_CLOSING"]
    user_source_confirmed: Literal[True]
    confirmed_at_utc: datetime
