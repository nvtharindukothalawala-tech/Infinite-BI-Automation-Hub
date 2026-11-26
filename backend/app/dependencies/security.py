"""Local development API authentication."""

import os
import secrets

from typing import Annotated

from fastapi import HTTPException, Security
from fastapi.security import APIKeyHeader

from backend.app.config import (
    API_TOKEN_ENVIRONMENT_VARIABLE,
    MINIMUM_API_TOKEN_LENGTH,
)


token_header = APIKeyHeader(
    name="X-API-Key",
    scheme_name="LocalAPIAccess",
    auto_error=False,
)


def require_api_access(
    supplied_token: Annotated[
        str | None,
        Security(token_header),
    ],
):

    expected_token = os.environ.get(
        API_TOKEN_ENVIRONMENT_VARIABLE,
        "",
    )

    if len(expected_token) < MINIMUM_API_TOKEN_LENGTH:

        raise HTTPException(
            status_code=503,
            detail="Protected API access is disabled.",
        )

    if (
        not supplied_token
        or not secrets.compare_digest(
            supplied_token.encode("utf-8"),
            expected_token.encode("utf-8"),
        )
    ):

        raise HTTPException(
            status_code=401,
            detail="Invalid or missing API token.",
        )


# Maintain compatibility with existing report,
# delivery and batch routers.

require_report_access = require_api_access
