"""Revenue and analytics API regression tests."""

import secrets

import pytest

from datetime import date

from fastapi.testclient import TestClient

from backend.app.main import app

from backend.app.schemas.revenue import (
    DailyRevenueResponse,
)

from backend.app.services import revenue, analytics

from backend.app.routers import revenue as revenue_router


def make_metrics(gross, returns):

    return {
        "sales_rows": 2,
        "returns_rows": 1,
        "gross_sales_cents": gross,
        "returns_cents": returns,
        "sales_cost_cents": 0,
        "returns_cost_cents": 0,
        "sold_qty": 2,
        "return_qty": 1,
    }


def make_comparison(today, yesterday):

    return {
        "today_cents": today,
        "yesterday_cents": yesterday,
        "delta_cents": today - yesterday,
    }


@pytest.fixture
def fictional_report():

    today = make_metrics(100000, 10000)

    yesterday = make_metrics(80000, 5000)

    comparison = make_comparison(
        90000,
        75000,
    )

    return DailyRevenueResponse.model_validate({
        "metadata": {
            "timezone": "Asia/Colombo",
            "generated_utc":
                "2026-01-02T06:00:00+00:00",
            "generated_local":
                "2026-01-02T11:30:00+05:30",
            "latest_sale":
                "2026-01-02T05:00:00+00:00",
            "latest_sale_local":
                "2026-01-02T10:30:00+05:30",
            "latest_return_date":
                "2026-01-02",
            "snapshot_loaded_local":
                "2026-01-02T11:00:00+05:30",
            "export_captured_at": None,
            "source_completeness_verified": False,
        },
        "run_id": 1,
        "today_date": "2026-01-02",
        "yesterday_date": "2026-01-01",

        "today": {
            "date": "2026-01-02",
            "entities": {
                "Demo Brand": {
                    "sector": "FASHION",
                    "segment": "DEMO",
                    "metrics": today,
                },
            },
            "groups": {
                "FASHION": today,
                "GRAND TOTAL": today,
            },
            "total": today,
            "reconciled": True,
        },

        "yesterday": {
            "date": "2026-01-01",
            "entities": {
                "Demo Brand": {
                    "sector": "FASHION",
                    "segment": "DEMO",
                    "metrics": yesterday,
                },
            },
            "groups": {
                "FASHION": yesterday,
                "GRAND TOTAL": yesterday,
            },
            "total": yesterday,
            "reconciled": True,
        },

        "entities": {
            "Demo Brand": comparison,
        },

        "groups": {
            "FASHION": comparison,
            "GRAND TOTAL": comparison,
        },

        "total": comparison,

        "comparison_mode":
            "AVAILABLE_TODAY_VS_FULL_RECORDED_YESTERDAY",

        "source_completeness_verified": False,
        "approval_status": "pending_business_review",
        "report_status": "DEVELOPMENT ONLY",
        "reconciled": True,
    })


@pytest.fixture
def client(monkeypatch, fictional_report):

    token = secrets.token_urlsafe(48)

    monkeypatch.setenv(
        "INFINITE_REPORT_API_TOKEN",
        token,
    )

    def fake_daily_revenue(run_id, report_date):

        if run_id != 1:

            raise revenue.SnapshotNotFoundError()

        if report_date != date(2026, 1, 2):

            raise revenue.ReportDateUnavailableError()

        return fictional_report.model_copy(
            deep=True
        )

    monkeypatch.setattr(
        revenue_router,
        "get_daily_revenue",
        fake_daily_revenue,
    )

    monkeypatch.setattr(
        analytics,
        "get_daily_revenue",
        fake_daily_revenue,
    )

    with TestClient(
        app,
        base_url="http://127.0.0.1",
        headers={"X-API-Key": token},
    ) as test_client:

        yield test_client


PARAMS = {
    "run_id": 1,
    "report_date": "2026-01-02",
}


ENDPOINTS = (
    "daily",
    "brands",
    "groups",
)


@pytest.mark.parametrize(
    "endpoint",
    ENDPOINTS,
)
def test_revenue_endpoint(client, endpoint):

    result = client.get(
        f"/api/revenue/{endpoint}",
        params=PARAMS,
    )

    assert result.status_code == 200


def test_daily_financial_metrics(client):

    data = client.get(
        "/api/revenue/daily",
        params=PARAMS,
    ).json()

    assert (
        data["today"]["total"]["net_revenue_cents"]
        == 90000
    )

    assert (
        data["yesterday"]["total"]["net_revenue_cents"]
        == 75000
    )

    assert data["total"]["delta_cents"] == 15000

    assert data["reconciled"] is True


def test_brand_reconciliation(client):

    data = client.get(
        "/api/revenue/brands",
        params=PARAMS,
    ).json()

    assert data["entity_count"] == 1

    assert data["entities"][0][
        "entity_name"
    ] == "Demo Brand"

    assert sum(
        item["comparison"]["today_cents"]
        for item in data["entities"]
    ) == data["total"]["today_cents"]


def test_group_overlap_warning(client):

    data = client.get(
        "/api/revenue/groups",
        params=PARAMS,
    ).json()

    assert data["group_count"] == 2

    assert data["groups_overlap"] is True

    grand_total = next(
        item
        for item in data["groups"]
        if item["group_name"] == "GRAND TOTAL"
    )

    assert grand_total["comparison"] == data["total"]


@pytest.mark.parametrize(
    "endpoint",
    ENDPOINTS,
)
def test_report_safety_metadata(client, endpoint):

    data = client.get(
        f"/api/revenue/{endpoint}",
        params=PARAMS,
    ).json()

    assert data["report_status"] == "DEVELOPMENT ONLY"

    assert data["source_completeness_verified"] is False

    assert (
        data["approval_status"]
        == "pending_business_review"
    )


@pytest.mark.parametrize(
    "endpoint",
    ENDPOINTS,
)
def test_unknown_snapshot(client, endpoint):

    result = client.get(
        f"/api/revenue/{endpoint}",
        params={
            **PARAMS,
            "run_id": 999,
        },
    )

    assert result.status_code == 404


@pytest.mark.parametrize(
    "endpoint",
    ENDPOINTS,
)
def test_invalid_run_id(client, endpoint):

    result = client.get(
        f"/api/revenue/{endpoint}",
        params={
            **PARAMS,
            "run_id": 0,
        },
    )

    assert result.status_code == 422


@pytest.mark.parametrize(
    "endpoint",
    ENDPOINTS,
)
def test_invalid_report_date(client, endpoint):

    result = client.get(
        f"/api/revenue/{endpoint}",
        params={
            **PARAMS,
            "report_date": "invalid",
        },
    )

    assert result.status_code == 422


@pytest.mark.parametrize(
    "endpoint",
    ENDPOINTS,
)
def test_unavailable_report_date(client, endpoint):

    result = client.get(
        f"/api/revenue/{endpoint}",
        params={
            **PARAMS,
            "report_date": "2099-01-01",
        },
    )

    assert result.status_code == 422


def test_api_consistency(client):

    results = [
        client.get(
            f"/api/revenue/{endpoint}",
            params=PARAMS,
        ).json()
        for endpoint in ENDPOINTS
    ]

    assert (
        results[0]["total"]
        == results[1]["total"]
        == results[2]["total"]
    )
