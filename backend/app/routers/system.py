"""Read-only system status endpoints."""

from datetime import datetime

from fastapi import APIRouter

from backend.app.config import (
    PROJECT_ROOT,
    APP_ENVIRONMENT,
    LOCAL_TIMEZONE,
    DISTRIBUTION_ENABLED,
    BATCH_EXECUTION_ENABLED,
)

from src.database import DATABASE_PATH
from src.delivery_history import DELIVERY_DB


router = APIRouter(tags=["System"])


@router.get(
    "/system/status",
    summary="Get operational system status",
)
def system_status():

    directories = {
        "incoming": PROJECT_ROOT / "data" / "incoming",
        "archive": PROJECT_ROOT / "data" / "archive",
        "reports": PROJECT_ROOT / "output" / "reports",
        "images": PROJECT_ROOT / "output" / "images",
        "logs": PROJECT_ROOT / "logs",
    }

    directory_status = {
        name: path.is_dir()
        for name, path in directories.items()
    }

    database_available = DATABASE_PATH.is_file()

    delivery_database_available = DELIVERY_DB.is_file()

    incoming_files = []

    if directories["incoming"].is_dir():

        incoming_files = [
            path
            for path in directories["incoming"].iterdir()
            if path.is_file()
            and path.suffix.lower() in (".xlsx", ".xls")
        ]

    report_count = len(
        list(directories["images"].glob("*.png"))
    )

    return {
        "status": "operational",
        "environment": APP_ENVIRONMENT,
        "timestamp": datetime.now(
            LOCAL_TIMEZONE
        ).isoformat(),
        "timezone": "Asia/Colombo",

        "database": {
            "available": database_available,
        },

        "delivery_database": {
            "available": delivery_database_available,
        },

        "directories": directory_status,

        "incoming": {
            "file_count": len(incoming_files),
        },

        "reports": {
            "image_count": report_count,
        },

        "safety": {
            "distribution_enabled": DISTRIBUTION_ENABLED,
            "batch_execution_enabled": BATCH_EXECUTION_ENABLED,
            "automatic_whatsapp_sending": False,
        },
    }
