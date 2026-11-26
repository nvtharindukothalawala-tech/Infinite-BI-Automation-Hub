"""Protected delivery monitoring endpoints."""

import logging
import sqlite3

from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Path,
    Response,
)

from backend.app.dependencies.security import (
    require_report_access,
)

from backend.app.schemas.deliveries import (
    DeliveryResponse,
    DeliveryListResponse,
)

from backend.app.services import deliveries


router = APIRouter(
    prefix="/deliveries",
    tags=["Delivery Management"],
    dependencies=[Depends(require_report_access)],
)

logger = logging.getLogger(__name__)


def execute_delivery_query(function, *args):

    try:

        return function(*args)

    except (sqlite3.Error, OSError):

        logger.error("Delivery database unavailable.")

        raise HTTPException(
            status_code=503,
            detail="Delivery database unavailable.",
        ) from None

    except (ValueError, TypeError, KeyError):

        logger.error("Invalid delivery metadata.")

        raise HTTPException(
            status_code=500,
            detail="Invalid delivery metadata.",
        ) from None


@router.get(
    "",
    response_model=DeliveryListResponse,
    summary="List delivery history",
)
def list_deliveries(response: Response):

    response.headers["Cache-Control"] = "no-store"

    return execute_delivery_query(
        deliveries.list_delivery_records
    )


@router.get(
    "/latest",
    response_model=DeliveryResponse,
    summary="Get latest delivery record",
)
def latest_delivery(response: Response):

    response.headers["Cache-Control"] = "no-store"

    result = execute_delivery_query(
        deliveries.get_latest_delivery
    )

    if result is None:

        raise HTTPException(
            status_code=404,
            detail="No delivery records available.",
        )

    return result


@router.get(
    "/{delivery_key}",
    response_model=DeliveryResponse,
    summary="Get specific delivery record",
)
def delivery_record(
    response: Response,
    delivery_key: Annotated[
        str,
        Path(min_length=1, max_length=100),
    ],
):

    response.headers["Cache-Control"] = "no-store"

    result = execute_delivery_query(
        deliveries.get_delivery_record,
        delivery_key,
    )

    if result is None:

        raise HTTPException(
            status_code=404,
            detail="Delivery record not found.",
        )

    return result


@router.post(
    "/prepare",
    summary="Delivery preparation currently disabled",
)
def prepare_delivery():

    raise HTTPException(
        status_code=403,
        detail=(
            "Delivery preparation is disabled "
            "pending business approval."
        ),
    )


@router.post(
    "/confirm",
    summary="Delivery confirmation currently disabled",
)
def confirm_delivery():

    raise HTTPException(
        status_code=403,
        detail=(
            "Delivery confirmation is disabled "
            "pending business approval."
        ),
    )
