"""Brand and business group analytics service."""

from backend.app.services.revenue import (
    get_daily_revenue,
)

from backend.app.schemas.analytics import (
    BrandAnalyticsItem,
    GroupAnalyticsItem,
    BrandAnalyticsResponse,
    GroupAnalyticsResponse,
)


def build_common_fields(report):

    return {
        "run_id": report.run_id,
        "today_date": report.today_date,
        "yesterday_date": report.yesterday_date,
        "metadata": report.metadata,
        "comparison_mode": report.comparison_mode,
        "source_completeness_verified":
            report.source_completeness_verified,
        "approval_status": report.approval_status,
        "report_status": report.report_status,
        "reconciled": report.reconciled,
        "total": report.total,
    }


def get_brand_analytics(run_id, report_date):

    report = get_daily_revenue(
        run_id,
        report_date,
    )

    entities = []

    for name, comparison in report.entities.items():

        today = report.today.entities[name]

        yesterday = report.yesterday.entities[name]

        entities.append(
            BrandAnalyticsItem(
                entity_name=name,
                sector=today.sector,
                segment=today.segment,
                today=today.metrics,
                yesterday=yesterday.metrics,
                comparison=comparison,
            )
        )

    entities.sort(
        key=lambda item: (
            -item.comparison.today_cents,
            item.entity_name,
        )
    )

    if sum(
        item.comparison.today_cents
        for item in entities
    ) != report.total.today_cents:

        raise ValueError(
            "Brand current-day reconciliation failed."
        )

    if sum(
        item.comparison.yesterday_cents
        for item in entities
    ) != report.total.yesterday_cents:

        raise ValueError(
            "Brand previous-day reconciliation failed."
        )

    return BrandAnalyticsResponse(
        **build_common_fields(report),
        entity_count=len(entities),
        entities=entities,
    )


def get_group_analytics(run_id, report_date):

    report = get_daily_revenue(
        run_id,
        report_date,
    )

    groups = []

    for name, comparison in report.groups.items():

        groups.append(
            GroupAnalyticsItem(
                group_name=name,
                today=report.today.groups[name],
                yesterday=report.yesterday.groups[name],
                comparison=comparison,
            )
        )

    return GroupAnalyticsResponse(
        **build_common_fields(report),
        group_count=len(groups),
        groups_overlap=True,
        groups=groups,
    )
