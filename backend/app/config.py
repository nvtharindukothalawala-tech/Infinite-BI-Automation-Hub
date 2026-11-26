"""Central API configuration."""

from pathlib import Path
from zoneinfo import ZoneInfo

PROJECT_ROOT = Path(__file__).resolve().parents[2]

APP_NAME = "Infinite BI & Automation Hub"
APP_VERSION = "0.1.0"
APP_ENVIRONMENT = "development"

API_PREFIX = "/api"

LOCAL_TIMEZONE = ZoneInfo("Asia/Colombo")

DATA_DIR = PROJECT_ROOT / "data"
OUTPUT_DIR = PROJECT_ROOT / "output"

DISTRIBUTION_ENABLED = False
BATCH_EXECUTION_ENABLED = False


# Local development security settings.

ALLOWED_HOSTS = [
    "127.0.0.1",
    "localhost",
]

API_TOKEN_ENVIRONMENT_VARIABLE = (
    "INFINITE_REPORT_API_TOKEN"
)

MINIMUM_API_TOKEN_LENGTH = 32
