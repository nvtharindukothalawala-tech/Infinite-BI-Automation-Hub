"""API health and service availability endpoints."""

from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel

from backend.app.config import (
    APP_NAME,
    APP_VERSION,
    APP_ENVIRONMENT,
    LOCAL_TIMEZONE,
    DISTRIBUTION_ENABLED,
    BATCH_EXECUTION_ENABLED,
)


router = APIRouter(tags=["Health"])


class HealthResponse(BaseModel):

    status: str
    service: str
    version: str
    environment: str
    timestamp: str
    timezone: str
    distribution_enabled: bool
    batch_execution_enabled: bool


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Check API health",
)
def health_check():

    return HealthResponse(
        status="healthy",
        service=APP_NAME,
        version=APP_VERSION,
        environment=APP_ENVIRONMENT,
        timestamp=datetime.now(
            LOCAL_TIMEZONE
        ).isoformat(),
        timezone="Asia/Colombo",
        distribution_enabled=DISTRIBUTION_ENABLED,
        batch_execution_enabled=BATCH_EXECUTION_ENABLED,
    )
