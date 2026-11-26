"""Revenue analytics REST API endpoints."""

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

from backend.app.schemas.revenue import (
    DailyRevenueResponse,
)

from backend.app.services.revenue import (
    get_daily_revenue,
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


@router.get(
    "/daily",
    response_model=DailyRevenueResponse,
    summary="Get daily revenue comparison",
)
def daily_revenue(
    response: Response,
    run_id: Annotated[int, Query(ge=1)],
    report_date: Annotated[date, Query()],
):

    response.headers["Cache-Control"] = "no-store"

    try:

        return get_daily_revenue(
            run_id,
            report_date,
        )

    except SnapshotNotFoundError:

        raise HTTPException(
            status_code=404,
            detail="Snapshot not found.",
        ) from None

    except ReportDateUnavailableError:

        raise HTTPException(
            status_code=422,
            detail=(
                "Report date is outside the "
                "recorded snapshot date range."
            ),
        ) from None

    except (sqlite3.Error, OSError):

        logger.exception(
            "Revenue database unavailable."
        )

        raise HTTPException(
            status_code=503,
            detail="Revenue database unavailable.",
        ) from None

    except (
        DailyRevenueError,
        RevenueError,
        ReportingError,
        ValueError,
        TypeError,
        KeyError,
    ):

        logger.exception(
            "Revenue calculation or validation failed."
        )

        raise HTTPException(
            status_code=500,
            detail="Revenue calculation failed.",
        ) from None
