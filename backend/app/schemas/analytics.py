"""Response models for brand and group analytics."""

from datetime import date

from pydantic import BaseModel

from backend.app.schemas.revenue import (
    RevenueMetadataResponse,
    RevenueMetricsResponse,
    RevenueComparisonResponse,
)


class BrandAnalyticsItem(BaseModel):

    entity_name: str
    sector: str
    segment: str

    today: RevenueMetricsResponse
    yesterday: RevenueMetricsResponse

    comparison: RevenueComparisonResponse


class GroupAnalyticsItem(BaseModel):

    group_name: str

    today: RevenueMetricsResponse
    yesterday: RevenueMetricsResponse

    comparison: RevenueComparisonResponse


class AnalyticsBaseResponse(BaseModel):

    run_id: int

    today_date: date
    yesterday_date: date

    currency: str = "LKR"
    monetary_unit: str = "cents"

    metadata: RevenueMetadataResponse

    comparison_mode: str
    source_completeness_verified: bool
    approval_status: str
    report_status: str

    reconciled: bool

    total: RevenueComparisonResponse


class BrandAnalyticsResponse(AnalyticsBaseResponse):

    entity_count: int
    entities: list[BrandAnalyticsItem]


class GroupAnalyticsResponse(AnalyticsBaseResponse):

    group_count: int
    groups_overlap: bool = True
    groups: list[GroupAnalyticsItem]
