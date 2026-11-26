"""Database snapshot REST API endpoints."""

import sqlite3
import logging

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path

from backend.app.schemas.snapshots import (
    SnapshotResponse,
    SnapshotListResponse,
)

from backend.app.services import snapshots


router = APIRouter(
    prefix="/snapshots",
    tags=["Snapshots"],
)

logger = logging.getLogger(__name__)


def execute_query(function, *args):

    try:

        return function(*args)

    except (sqlite3.Error, OSError):

        logger.exception(
            "Snapshot database query failed."
        )

        raise HTTPException(
            status_code=503,
            detail="Analytics database unavailable.",
        ) from None

    except (ValueError, TypeError):

        logger.exception(
            "Invalid snapshot metadata."
        )

        raise HTTPException(
            status_code=500,
            detail="Invalid snapshot metadata.",
        ) from None


@router.get(
    "",
    response_model=SnapshotListResponse,
    summary="List database snapshots",
)
def list_database_snapshots():

    return execute_query(
        snapshots.list_snapshots
    )


@router.get(
    "/latest",
    response_model=SnapshotResponse,
    summary="Get latest database snapshot",
)
def latest_database_snapshot():

    result = execute_query(
        snapshots.get_latest_snapshot
    )

    if result is None:

        raise HTTPException(
            status_code=404,
            detail="No database snapshots available.",
        )

    return result


@router.get(
    "/{run_id}",
    response_model=SnapshotResponse,
    summary="Get a specific database snapshot",
)
def database_snapshot(
    run_id: Annotated[int, Path(ge=1)],
):

    result = execute_query(
        snapshots.get_snapshot,
        run_id,
    )

    if result is None:

        raise HTTPException(
            status_code=404,
            detail="Snapshot not found.",
        )

    return result


from typing import Annotated as DateAnnotated
import sqlite3 as date_sqlite

from fastapi import (
    Path as DatePath,
    Response as DateResponse,
    HTTPException as DateHTTPException,
)

from backend.app.schemas.reporting_dates import (
    ReportingDateListResponse,
)

from backend.app.services.reporting_dates import (
    get_reporting_dates,
)


@router.get(
    "/{run_id}/dates",
    response_model=ReportingDateListResponse,
    summary="List available reporting dates",
)
def snapshot_reporting_dates(
    response: DateResponse,
    run_id: DateAnnotated[int, DatePath(ge=1)],
):

    response.headers["Cache-Control"] = "no-store"

    try:

        result = get_reporting_dates(run_id)

    except (OSError, date_sqlite.Error):

        raise DateHTTPException(
            status_code=503,
            detail="Analytics database unavailable.",
        ) from None

    except (ValueError, TypeError, KeyError):

        raise DateHTTPException(
            status_code=500,
            detail="Invalid reporting date metadata.",
        ) from None

    if result is None:

        raise DateHTTPException(
            status_code=404,
            detail="Snapshot not found.",
        )

    return result
