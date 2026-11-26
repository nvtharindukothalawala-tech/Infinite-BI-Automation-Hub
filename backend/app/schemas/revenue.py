"""Validated response schemas for revenue analytics."""

from datetime import date

from pydantic import BaseModel, ConfigDict, computed_field


class RevenueMetricsResponse(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    sales_rows: int
    returns_rows: int
    gross_sales_cents: int
    returns_cents: int
    sales_cost_cents: int
    returns_cost_cents: int
    sold_qty: float
    return_qty: float

    @computed_field
    @property
    def net_revenue_cents(self) -> int:

        return self.gross_sales_cents - self.returns_cents


class EntityMetricsResponse(BaseModel):

    sector: str
    segment: str
    metrics: RevenueMetricsResponse


class RevenueComparisonResponse(BaseModel):

    today_cents: int
    yesterday_cents: int
    delta_cents: int


class RevenueMetadataResponse(BaseModel):

    timezone: str
    generated_utc: str
    generated_local: str
    latest_sale: str | None
    latest_sale_local: str | None
    latest_return_date: str | None
    snapshot_loaded_local: str
    export_captured_at: str | None
    source_completeness_verified: bool


class DailyPeriodResponse(BaseModel):

    date: date
    entities: dict[str, EntityMetricsResponse]
    groups: dict[str, RevenueMetricsResponse]
    total: RevenueMetricsResponse
    reconciled: bool


class DailyRevenueResponse(BaseModel):

    metadata: RevenueMetadataResponse

    run_id: int

    today_date: date
    yesterday_date: date

    today: DailyPeriodResponse
    yesterday: DailyPeriodResponse

    entities: dict[str, RevenueComparisonResponse]
    groups: dict[str, RevenueComparisonResponse]

    total: RevenueComparisonResponse

    comparison_mode: str
    source_completeness_verified: bool
    approval_status: str
    report_status: str
    reconciled: bool
