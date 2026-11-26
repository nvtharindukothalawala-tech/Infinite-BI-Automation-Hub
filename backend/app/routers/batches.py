"""Protected batch monitoring endpoints."""

import logging

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Response,
)

from backend.app.dependencies.security import (
    require_report_access,
)

from backend.app.schemas.batches import (
    BatchReadinessResponse,
    BatchRecordResponse,
    BatchHistoryResponse,
)

from backend.app.services import batches


router = APIRouter(
    prefix="/batches",
    tags=["Batch Processing"],
    dependencies=[
        Depends(require_report_access)
    ],
)

logger = logging.getLogger(__name__)


def execute_batch_query(function):

    try:

        return function()

    except OSError:

        logger.error(
            "Batch monitoring resources unavailable."
        )

        raise HTTPException(
            status_code=503,
            detail="Batch monitoring unavailable.",
        ) from None

    except (
        ValueError,
        TypeError,
        KeyError,
    ):

        logger.error(
            "Batch metadata requires review."
        )

        raise HTTPException(
            status_code=409,
            detail="Batch metadata requires review.",
        ) from None


@router.get(
    "/status",
    response_model=BatchReadinessResponse,
    summary="Check current batch readiness",
)
def batch_status(response: Response):

    response.headers["Cache-Control"] = "no-store"

    return execute_batch_query(
        batches.get_batch_readiness
    )


@router.get(
    "/history",
    response_model=BatchHistoryResponse,
    summary="List archived processing batches",
)
def batch_history(response: Response):

    response.headers["Cache-Control"] = "no-store"

    return execute_batch_query(
        batches.list_batch_history
    )


@router.get(
    "/latest",
    response_model=BatchRecordResponse,
    summary="Get latest recorded batch",
)
def latest_batch(response: Response):

    response.headers["Cache-Control"] = "no-store"

    result = execute_batch_query(
        batches.get_latest_batch
    )

    if result is None:

        raise HTTPException(
            status_code=404,
            detail="No archived batches available.",
        )

    return result


@router.post(
    "/process",
    summary="Batch execution currently disabled",
)
def process_batch():

    raise HTTPException(
        status_code=403,
        detail=(
            "Batch execution through the API "
            "is disabled pending approval."
        ),
    )
