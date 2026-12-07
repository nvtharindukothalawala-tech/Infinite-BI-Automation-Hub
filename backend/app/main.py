
"""Main FastAPI application with local access controls."""

from fastapi import FastAPI, Depends, Request

from starlette.middleware.trustedhost import (
    TrustedHostMiddleware,
)

from backend.app.config import (
    APP_NAME,
    APP_VERSION,
    API_PREFIX,
    ALLOWED_HOSTS,
)

from backend.app.dependencies.security import (
    require_api_access,
)

from backend.app.routers import (
    health,
    system,
    snapshots,
    revenue,
    analytics,
    reports,
    deliveries,
    batches,
    imports,
    whatsapp,
)


OPENAPI_TAGS = [
    {
        "name": "General",
        "description": "Application information.",
    },
    {
        "name": "Health",
        "description": "Public API availability checks.",
    },
    {
        "name": "System",
        "description": "Protected operational system monitoring.",
    },
    {
        "name": "Snapshots",
        "description": "Read-only analytics database snapshots.",
    },
    {
        "name": "Revenue Analytics",
        "description": (
            "Daily revenue comparisons and business analytics. "
            "All monetary amounts are expressed in integer LKR cents."
        ),
    },
    {
        "name": "Reports",
        "description": (
            "Validated report metadata, PNG previews and "
            "Excel downloads with SHA256 verification."
        ),
    },
    {
        "name": "Delivery Management",
        "description": (
            "Read-only WhatsApp delivery monitoring. "
            "Preparation and confirmation remain disabled."
        ),
    },
    {
        "name": "Batch Processing",
        "description": (
            "Incoming file readiness and archived batch monitoring. "
            "API batch execution remains disabled."
        ),
    },
    {
        "name": "WhatsApp",
        "description": (
            "Protected local WhatsApp connection monitoring "
            "and authorized test group retrieval. "
            "Actual message delivery remains disabled."
        ),
    },
]


app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
    description=(
        "Development REST API for hourly sales reporting, "
        "revenue analytics, report validation and "
        "semi-automated delivery management."
    ),
    openapi_tags=OPENAPI_TAGS,
    docs_url="/docs",
    redoc_url="/redoc",
)


@app.middleware("http")
async def security_headers(
    request: Request,
    call_next,
):

    response = await call_next(request)

    response.headers["X-Content-Type-Options"] = (
        "nosniff"
    )

    response.headers["X-Frame-Options"] = "DENY"

    response.headers["Referrer-Policy"] = (
        "no-referrer"
    )

    response.headers["Cache-Control"] = "no-store"

    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), geolocation=()"
    )

    return response


app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=ALLOWED_HOSTS,
    www_redirect=False,
)


# Public health endpoint
app.include_router(
    health.router,
    prefix=API_PREFIX,
)


# Protected application routers
protected_routers = (
    system.router,
    snapshots.router,
    revenue.router,
    analytics.router,
    reports.router,
    deliveries.router,
    batches.router,
    imports.router,
    whatsapp.router,
)


# Apply existing API authentication to all protected routers
for router in protected_routers:

    app.include_router(
        router,
        prefix=API_PREFIX,
        dependencies=[
            Depends(require_api_access)
        ],
    )


@app.get("/", tags=["General"])
def root():

    return {
        "service": APP_NAME,
        "version": APP_VERSION,
        "status": "running",
        "documentation": "/docs",
        "health": "/api/health",
        "protected_api_requires_token": True,
    }
