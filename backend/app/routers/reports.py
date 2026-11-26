"""Archived report REST API endpoints."""

import logging

from datetime import date
from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Response,
)

from backend.app.dependencies.security import (
    require_report_access,
)

from backend.app.schemas.reports import (
    ArchivedReportResponse,
)

from backend.app.services.reports import (
    ArchivedReportError,
    get_report_metadata,
    get_report_file,
)

from src.report_selector import ReportSelectionError


router = APIRouter(
    prefix="/reports",
    tags=["Reports"],
)

logger = logging.getLogger(__name__)


def execute_report_query(function, *args):

    try:

        return function(*args)

    except (
        ReportSelectionError,
        ArchivedReportError,
        OSError,
        ValueError,
        TypeError,
        KeyError,
    ):

        logger.warning(
            "Archived report validation failed."
        )

        raise HTTPException(
            status_code=409,
            detail="No valid report available for this request.",
        ) from None


@router.get(
    "/latest",
    response_model=ArchivedReportResponse,
    summary="Get validated archived report metadata",
)
def latest_report(
    response: Response,
    report_date: Annotated[date, Query()],
):

    response.headers["Cache-Control"] = "no-store"

    return execute_report_query(
        get_report_metadata,
        report_date,
    )


@router.get(
    "/image",
    dependencies=[Depends(require_report_access)],
    summary="Preview a verified PNG report",
    response_class=Response,
    responses={
        200: {
            "content": {"image/png": {}}
        }
    },
)
def report_image(
    report_date: Annotated[date, Query()],
    batch_id: Annotated[
        str,
        Query(min_length=1, max_length=100),
    ],
):

    result = execute_report_query(
        get_report_file,
        report_date,
        "image",
        batch_id,
    )

    return Response(
        content=result["content"],
        media_type="image/png",
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Report-SHA256": result["sha256"],
            "X-Report-Status": result["report_status"],
            "X-Distribution-Enabled": "false",
        },
    )


@router.get(
    "/download",
    dependencies=[Depends(require_report_access)],
    summary="Download a verified Excel report",
    response_class=Response,
)
def download_report(
    report_date: Annotated[date, Query()],
    batch_id: Annotated[
        str,
        Query(min_length=1, max_length=100),
    ],
    variant: Literal["formula", "values"] = "values",
):

    result = execute_report_query(
        get_report_file,
        report_date,
        variant,
        batch_id,
    )

    filename = result["filename"]

    return Response(
        content=result["content"],
        media_type=(
            "application/vnd.openxmlformats-"
            "officedocument.spreadsheetml.sheet"
        ),
        headers={
            "Content-Disposition":
                f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Report-SHA256": result["sha256"],
            "X-Report-Status": result["report_status"],
            "X-Distribution-Enabled": "false",
        },
    )
