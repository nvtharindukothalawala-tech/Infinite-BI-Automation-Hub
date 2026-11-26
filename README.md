# Infinite BI & Automation Hub

## Project Overview

Automated hourly sales reporting and management
notification system for Infinite Business Ventures.

## Fixed System Architecture

1. SOP Browser Automation
2. Raw Data Storage
3. ETL and Data Validation
4. Central Analytics Database
5. Business Logic Engine
6. Excel and Google Sheets Reporting
7. FastAPI Backend
8. Next.js Frontend
9. Report Image Generation
10. WhatsApp Notification Integration

## Technology Stack

- Python
- Pandas
- OpenPyXL
- SQLite
- PostgreSQL (future production deployment)
- Playwright
- FastAPI
- Next.js
- TypeScript
- Google Sheets API
- Pytest
- Git and GitHub

## Mandatory Data Rules

- Use the standard 26-column sales schema.
- Remove VAT Amount by column name.
- Remove Total (incl. VAT) by column name.
- Use Sales Amount for proposed sales calculations.
- Confirm revenue definitions before production reporting.
- Map columns using header names.
- Keep sales and returns transaction tables separate.
- Never directly join transaction lines using Bill No alone.
- Prevent duplicate processing of cumulative exports.
- Validate financial totals before publishing reports.
- Preserve existing company workbook structures.
- Never modify original source files.

## Development Rules

- Develop one feature at a time.
- Test every feature before moving forward.
- Maintain the approved system architecture.
- Commit verified changes to GitHub.
- Never publish confidential company data.
- Never commit passwords or authentication files.
- Obtain approval before production integration.

## Current Status

Project initialization in progress.
Production integration has not started.

## Next.js Management Dashboard

The project includes a responsive management dashboard
built using Next.js, TypeScript, Tailwind CSS and FastAPI.

| Module | Implementation status |
|---|---|
| Management Overview | Implemented |
| Revenue Analytics | Implemented |
| Brand Performance | Implemented |
| Business Groups | Implemented |
| Report Center | Implemented |
| Delivery Center | Implemented |
| Batch Management | Implemented |
| System Monitoring | Implemented |

### Recorded Validation Results

| Test suite | Passed | Failed |
|---|---:|---:|
| Backend regression | 387 | 0 |
| Frontend integration and security | 51 | 0 |
| Manual functional acceptance | 85 | 0 |

The frontend integration and security suite passed
in both development and production modes.

### Frontend Documentation

See [Next.js Frontend Documentation](docs/NEXTJS_FRONTEND.md)
for architecture, installation, configuration,
testing and operational limitations.

### Deployment Status

Restricted local evaluation only.

Individual user authentication, role-based authorization,
HTTPS deployment and operational approval remain pending.

Batch execution, report distribution and automatic
WhatsApp sending remain disabled through the dashboard.

## Supervisor Installation and Startup

See the [Supervisor Installation Guide](docs/SUPERVISOR_SETUP.md) for installation and configuration instructions.

### One-Command Startup

Run from the project root:

    .\scripts\start_system.ps1

Dashboard: http://127.0.0.1:3000

The system remains restricted to authorized local evaluation.
Batch execution and automatic report distribution remain disabled.

## Final Project Documentation

- [System Architecture](docs/ARCHITECTURE.md)
- [Backend Technical Guide](docs/FASTAPI_BACKEND.md)
- [Frontend Technical Guide](docs/NEXTJS_FRONTEND.md)
- [WhatsApp Delivery Architecture](docs/WHATSAPP_DELIVERY.md)
- [Supervisor Installation Guide](docs/SUPERVISOR_SETUP.md)
- [Dashboard User Handbook](docs/USER_HANDBOOK.md)
- [Testing and Security](docs/TESTING_AND_SECURITY.md)
- [Final Project Handover](docs/PROJECT_HANDOVER.md)

Current release scope: Restricted local evaluation.

Production deployment and operational distribution require separate company approval.
