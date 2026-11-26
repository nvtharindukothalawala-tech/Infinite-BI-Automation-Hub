# Infinite BI & Automation Hub

## FastAPI Backend Documentation

Version: 0.1.0

Environment: Development

## 1. Overview

The FastAPI backend provides controlled access to the existing
hourly sales reporting and business analytics engine.

The application integrates:

- SQLite analytics database
- Daily revenue calculation engine
- Brand and business group analytics
- Validated report archives
- WhatsApp delivery history
- Scheduler and batch readiness monitoring

## 2. Start the Backend

Activate the project virtual environment and install dependencies.

    python -m pip install -r requirements.txt

Generate a temporary local API token in PowerShell.

    $env:INFINITE_REPORT_API_TOKEN = (
        python -c "import secrets; print(secrets.token_urlsafe(48))"
    ).Trim()

Start the server in the same terminal.

    python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload

## 3. Documentation URLs

- Homepage: http://127.0.0.1:8000/
- Swagger UI: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc
- OpenAPI schema: http://127.0.0.1:8000/openapi.json

## 4. Authentication

Protected endpoints require the X-API-Key HTTP header.

The token is read from:

    INFINITE_REPORT_API_TOKEN

Never commit API tokens to GitHub or expose them in browser-side
JavaScript.

The future Next.js application should access FastAPI through
server-side integration.

## 5. API Endpoint Reference

| Method | Endpoint | Authentication |
|--------|----------|----------------|
| GET | / | No |
| GET | /api/health | No |
| GET | /api/system/status | Yes |
| GET | /api/snapshots | Yes |
| GET | /api/snapshots/latest | Yes |
| GET | /api/snapshots/{run_id} | Yes |
| GET | /api/snapshots/{run_id}/dates | Yes |
| GET | /api/revenue/daily | Yes |
| GET | /api/revenue/brands | Yes |
| GET | /api/revenue/groups | Yes |
| GET | /api/reports/latest | Yes |
| GET | /api/reports/image | Yes |
| GET | /api/reports/download | Yes |
| GET | /api/deliveries | Yes |
| GET | /api/deliveries/latest | Yes |
| GET | /api/deliveries/{delivery_key} | Yes |
| POST | /api/deliveries/prepare | Yes - Disabled |
| POST | /api/deliveries/confirm | Yes - Disabled |
| GET | /api/batches/status | Yes |
| GET | /api/batches/history | Yes |
| GET | /api/batches/latest | Yes |
| POST | /api/batches/process | Yes - Disabled |

## 6. Revenue Request Parameters

Revenue endpoints require:

- run_id: Positive database snapshot ID
- report_date: ISO date in YYYY-MM-DD format

Example:

    /api/revenue/daily?run_id=2&report_date=2026-11-25

All monetary fields ending in _cents are integer LKR cents.

The frontend must divide cents by 100 for currency display.

Revenue comparisons use available current-day records against
the full recorded previous day, not a same-hour comparison.

Missing source records must not be interpreted as verified
zero business activity.

Business reporting groups contain overlapping subtotals and
must not be summed together.

## 7. Report Access

Request validated metadata using:

    /api/reports/latest?report_date=2026-11-25

The response provides:

- PNG preview URL
- Formula Excel download URL
- Values Excel download URL
- Batch identifier
- Report integrity status
- Distribution status

Report file requests require authentication and batch identity
verification.

Files are verified against archive manifest SHA256 hashes
and expected file sizes before being returned.

## 8. HTTP Status Codes

| Code | Meaning |
|------|---------|
| 200 | Successful request |
| 400 | Invalid HTTP host |
| 401 | Missing or invalid API token |
| 403 | Operation disabled |
| 404 | Requested record not found |
| 409 | Report or archive validation conflict |
| 422 | Invalid request parameters |
| 500 | Internal calculation or validation failure |
| 503 | Protected access or required resource unavailable |

## 9. Development Security

- Localhost-only server binding
- Shared API token authentication
- Trusted HTTP host validation
- Constant-time token comparison
- No-store response cache policy
- Read-only database access for monitoring
- No unrestricted CORS
- Validated archived report access

## 10. Current Restrictions

- Reports remain DEVELOPMENT ONLY.
- Source completeness is not independently verified.
- Business approval remains pending.
- Automatic WhatsApp sending is disabled.
- API delivery preparation is disabled.
- API delivery confirmation is disabled.
- API batch execution is disabled.
- Production authentication and individual user roles are pending.

The current backend must not be exposed directly to the
company network or public internet.

## 11. Future Frontend Integration

The Next.js management dashboard will provide:

- System health monitoring
- Snapshot selection
- Revenue KPI cards
- Brand performance charts
- Business group comparisons
- Report previews and downloads
- Delivery monitoring
- Batch processing status

API tokens must remain on the server side.

## 12. Testing

Run the regression test suite using:

    python -m pytest -q

Use fictional fixtures and isolated temporary databases for
repeatable automated testing.

Do not commit confidential company datasets, generated reports,
database files or credentials to GitHub.
