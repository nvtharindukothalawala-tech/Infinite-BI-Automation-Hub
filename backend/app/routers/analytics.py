"""Brand and business group REST API endpoints."""

import logging
import sqlite3

from datetime import date
from typing import Annotated

from fastapi import (
    APIRouter,
    HTTPException,
    Query,
    Response,
)

from backend.app.schemas.analytics import (
    BrandAnalyticsResponse,
    GroupAnalyticsResponse,
)

from backend.app.services.analytics import (
    get_brand_analytics,
    get_group_analytics,
)

from backend.app.services.revenue import (
    SnapshotNotFoundError,
    ReportDateUnavailableError,
)

from src.daily_revenue import DailyRevenueError
from src.revenue import RevenueError
from src.reporting import ReportingError


router = APIRouter(
    prefix="/revenue",
    tags=["Revenue Analytics"],
)

logger = logging.getLogger(__name__)


def execute_analytics(function, run_id, report_date):

    try:

        return function(run_id, report_date)

    except SnapshotNotFoundError:

        raise HTTPException(
            status_code=404,
            detail="Snapshot not found.",
        ) from None

    except ReportDateUnavailableError:

        raise HTTPException(
            status_code=422,
            detail="Report date outside snapshot range.",
        ) from None

    except (sqlite3.Error, OSError):

        logger.error(
            "Analytics database unavailable."
        )

        raise HTTPException(
            status_code=503,
            detail="Analytics database unavailable.",
        ) from None

    except (
        DailyRevenueError,
        RevenueError,
        ReportingError,
        ValueError,
        TypeError,
        KeyError,
    ):

        logger.error(
            "Analytics calculation or validation failed."
        )

        raise HTTPException(
            status_code=500,
            detail="Analytics calculation failed.",
        ) from None


@router.get(
    "/brands",
    response_model=BrandAnalyticsResponse,
    summary="Get brand-wise revenue analytics",
)
def brand_analytics(
    response: Response,
    run_id: Annotated[int, Query(ge=1)],
    report_date: Annotated[date, Query()],
):

    response.headers["Cache-Control"] = "no-store"

    return execute_analytics(
        get_brand_analytics,
        run_id,
        report_date,
    )


@router.get(
    "/groups",
    response_model=GroupAnalyticsResponse,
    summary="Get business group revenue analytics",
)
def group_analytics(
    response: Response,
    run_id: Annotated[int, Query(ge=1)],
    report_date: Annotated[date, Query()],
):

    response.headers["Cache-Control"] = "no-store"

    return execute_analytics(
        get_group_analytics,
        run_id,
        report_date,
    )
