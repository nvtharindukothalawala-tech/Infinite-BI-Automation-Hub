# Infinite BI & Automation Hub

## Next.js Management Dashboard

### 1. Overview

The Infinite BI frontend provides a centralized management
dashboard for monitoring retail revenue, reporting workflows,
data snapshots, report archives and operational system status.

The application is designed for restricted local development
and internal evaluation.

### 2. Technology Stack

- Next.js
- React
- TypeScript
- Tailwind CSS
- shadcn/ui
- Lucide React
- Recharts
- Zod
- FastAPI
- SQLite
- Python
- HTTPX

### 3. Application Architecture

Browser
    |
    v
Next.js Management Dashboard
    |
    v
Server-side API Client and Zod Validation
    |
    v
Authenticated FastAPI Backend
    |
    +-- Analytics Database
    +-- Delivery Database
    +-- Revenue Calculation Engine
    +-- Report Archive
    +-- Batch Processing Diagnostics

API credentials remain within the server-side environment.

### 4. Dashboard Modules

| Route | Module |
|-------|--------|
| / | Management Overview |
| /revenue | Revenue Analytics |
| /brands | Brand Performance |
| /groups | Business Groups |
| /reports | Report Center |
| /deliveries | Delivery Center |
| /batches | Batch Management |
| /system | System Monitoring |

### 5. Implemented Features

#### Management Overview

- Reporting-day revenue KPIs
- Previous-day revenue comparison
- Revenue difference
- Returns monitoring
- Data freshness indicators
- Reporting context and limitations

#### Revenue Analytics

- Database snapshot selection
- Reporting date selection
- Gross sales and returns
- Net revenue comparison
- Reconciliation checks
- Missing-data handling

#### Brand Performance

- Brand-level revenue analytics
- Ranking visualization
- Sector filtering
- Search and sorting
- Reconciled brand totals

#### Business Groups

- Business sector analytics
- Subgroup comparison
- Grand total reconciliation
- Overlapping group safeguards

#### Report Center

- Archived report date selection
- PNG preview
- Image zoom controls
- PNG download
- Formula workbook download
- Values workbook download
- SHA-256 integrity verification
- Report identity validation

#### Delivery Center

- Delivery status monitoring
- Search and status filtering
- Delivery history
- Archive association verification
- Disabled preparation and confirmation actions

#### Batch Management

- Incoming file readiness
- Batch processing history
- Snapshot association
- Report archive association
- Disabled execution controls

#### System Monitoring

- Backend health
- Database availability
- Directory availability
- Snapshot history
- Pipeline readiness
- Report availability
- Operational safety controls

### 6. Responsive Design

The application supports desktop, tablet and mobile layouts.

Implemented improvements include:

- Persistent desktop sidebar
- Mobile navigation dialog
- Responsive header
- Adaptive KPI cards
- Scrollable tables
- Responsive charts
- Report preview zoom
- Loading skeletons
- Error boundaries
- Custom not-found page
- Keyboard navigation
- Reduced-motion support

### 7. Local Environment Configuration

Create frontend/.env.local locally.

Required variables:

    INFINITE_API_BASE_URL=http://127.0.0.1:8000
    INFINITE_REPORT_API_TOKEN=<GENERATE_A_LOCAL_SECRET>

The token must contain at least 32 characters.

Never commit the actual environment file or API token.

The backend and frontend must use the same locally
configured API token.

### 8. Backend Startup

From the repository root:

    .venv\Scripts\Activate.ps1
    python scripts/start_backend.py

Backend address:

    http://127.0.0.1:8000

### 9. Frontend Development Startup

From the frontend directory:

    npm ci
    npm run dev -- --hostname 127.0.0.1

Dashboard address:

    http://127.0.0.1:3000

### 10. Production-mode Local Startup

From the frontend directory:

    npm ci
    npm run build
    npm run start -- --hostname 127.0.0.1 --port 3000

Production-mode compilation does not authorize company-wide
or public deployment.

### 11. Validation Commands

Frontend:

    npx tsc --noEmit
    npx eslint . --max-warnings 0
    npm audit
    npm run build

Backend regression tests:

    python -m pytest -q

Frontend integration and security tests:

    python scripts/verify_frontend.py

Both local servers must be running before executing the
frontend integration tests.

The integration suite requires an available completed
report archive and associated database snapshot.

### 12. Recorded Test Results

Backend regression tests:

- Passed: 387
- Failed: 0
- Existing deprecation warnings: 1

Frontend integration and security verification:

- Passed: 51
- Failed: 0

The same frontend verification suite passed in both
development and production modes.

Recorded manual functional acceptance checks:

- Passed: 85

The test results describe the verified local configuration
and are not a comprehensive production security certification.

### 13. Security Controls

- Server-side API authentication
- Local loopback API configuration
- API credential exclusion from browser responses
- Strict API response validation
- Report file identity verification
- SHA-256 integrity validation
- Restricted report request parameters
- Untrusted host rejection for the file proxy
- Cross-site report request protection
- No-store response handling
- Confidential-file Git exclusions

### 14. Operational Safety

The following operational actions remain disabled:

- Dashboard-triggered batch execution
- Report distribution
- WhatsApp delivery preparation
- Delivery confirmation
- Automatic WhatsApp sending

The dashboard is currently a read-only management
and monitoring interface.

### 15. Known Limitations

- Source system completeness is not independently verified.
- Live source-system integration is not available.
- Revenue comparisons are not necessarily same-hour comparisons.
- Individual frontend authentication is not implemented.
- Role-based authorization is not implemented.
- HTTPS deployment is pending.
- Company-wide distribution requires authorization.
- Browser automation and full Git history secret scanning
  remain future verification tasks.

### 16. Confidential Data Policy

The repository must not contain:

- Actual company sales or return datasets
- Generated operational reports
- Local analytics or delivery databases
- Customer contact details
- API credentials
- Environment secrets
- Operational logs
- Actual report screenshots
- Generated build directories

All operational company data must remain within
authorized local storage.

### 17. Project Repository

https://github.com/nvtharindukothalawala-tech/Infinite-BI-Automation-Hub

Repository access must remain restricted to authorized users.
