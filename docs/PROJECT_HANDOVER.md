# Infinite BI & Automation Hub
## Final Project Handover

Organization: Infinite Business Ventures
Prepared by: Tharindu Kothalawala
Position: Data Analyst Intern
Institution: Sri Lanka Technological Campus
Degree: B.Sc. (Hons) Data Science
Version: 0.1.0
Date: 26 November 2026
Release status: Restricted Local Evaluation

## 1. Executive Summary

Infinite BI & Automation Hub is an integrated retail
reporting and management analytics system developed
to reduce repetitive manual data processing and
management reporting activities.

The solution combines data engineering, financial
analytics, report automation, backend API services
and a responsive management dashboard.

The implemented system has successfully completed
the recorded development and synthetic integration
testing activities.

## 2. Business Problem

The existing reporting process requires repeated
manual activities, including:

- Downloading sales and returns exports.
- Preparing and validating transaction data.
- Updating financial reporting worksheets.
- Calculating brand and sector revenue.
- Generating management report screenshots.
- Preparing information for management distribution.

These activities create repetitive workloads and
potential opportunities for reporting errors.

## 3. Project Objectives

- Reduce repetitive reporting activities.
- Improve financial calculation consistency.
- Establish a structured data architecture.
- Automate Excel and PNG report generation.
- Provide centralized management analytics.
- Improve reporting traceability.
- Introduce validation and reconciliation controls.
- Support future authorized delivery automation.

## 4. Delivered System Architecture

The implemented workflow consists of:

    Manual SOP exports
            |
    Incoming file detection
            |
    Batch confirmation and validation
            |
    Data ingestion and cleaning
            |
    Business entity mapping
            |
    SQLite database snapshots
            |
    Revenue calculation and reconciliation
            |
    Excel and PNG report generation
            |
    Report archive and metadata
            |
    FastAPI backend
            |
    Next.js management dashboard

The Windows scheduler provides dry-run readiness
monitoring.

The delivery foundation supports development-stage
notification and delivery-state management.

Operational report distribution remains disabled.

## 5. Technology Stack

| Layer | Technology |
|---|---|
| Data processing | Python and pandas |
| Financial storage | SQLite |
| Excel automation | openpyxl |
| Image generation | Pillow |
| Backend API | FastAPI |
| Frontend | Next.js and React |
| Programming language | TypeScript |
| Styling | Tailwind CSS |
| UI components | shadcn/ui |
| Visualization | Recharts |
| Runtime validation | Zod |
| Scheduling | Windows Task Scheduler |
| Testing | pytest and HTTPX |
| Version control | Git and GitHub |

## 6. Delivered Development Milestones

| Feature | Delivery status |
|---|---|
| Project initialization | Implemented |
| Data ingestion | Implemented |
| Data cleaning and validation | Implemented |
| Business entity mapping | Implemented |
| SQLite database architecture | Implemented |
| Revenue calculation engine | Implemented |
| Excel report generation | Implemented |
| Google Sheets demonstration | Implemented, fictional demo only |
| PNG report generation | Implemented |
| Automatic dump detection | Implemented |
| Scheduler integration | Implemented, dry-run mode |
| WhatsApp delivery foundation | Implemented, sending disabled |
| FastAPI backend | Implemented |
| Next.js management dashboard | Implemented |
| Final testing and handover | Final release verification pending |

Implementation status does not imply operational
deployment approval.

## 7. Management Dashboard

Eight dashboard modules are available:

1. Management Overview
2. Revenue Analytics
3. Brand Performance
4. Business Groups
5. Report Center
6. Delivery Center
7. Batch Management
8. System Monitoring

The dashboard provides responsive navigation,
financial indicators, interactive analytics,
report previews and operational monitoring.

## 8. Data Engineering Capabilities

Implemented capabilities include:

- Standard sales and returns schema validation.
- Removal of accidental VAT export fields.
- Transaction date normalization.
- Numeric field validation.
- Business location mapping.
- Financial reconciliation.
- Database snapshot management.
- Duplicate snapshot prevention.
- Transaction rollback.
- Source file fingerprinting.
- Batch manifest generation.
- Report archive verification.

## 9. Financial Reporting Capabilities

Net revenue is calculated using recorded sales
amounts minus recorded return amounts.

The system generates:

- Reporting-day revenue.
- Previous-day revenue.
- Daily revenue difference.
- Brand-level financial performance.
- Business sector financial performance.
- Subgroup comparisons.
- Reconciled grand totals.

Daily comparisons use available reporting-day
records against full recorded previous-day records.

Same-hour comparison is not currently guaranteed.

## 10. Report Generation

Generated report artifacts include:

- Formula-based Excel workbook.
- Values-only Excel workbook.
- PNG management report.

The implemented reporting layout contains:

- 25 reporting rows.
- 54 financial cells.
- 32 preserved Excel formulas.
- Financial subtotal validation.
- Report metadata.
- Development-only report labels.

The verified PNG report dimensions are:

1600 x 1900 pixels.

## 11. Backend API

The FastAPI backend provides 22 documented
API operations.

Supported functionality includes:

- Health monitoring.
- System information.
- Database snapshots.
- Available reporting dates.
- Daily revenue.
- Brand analytics.
- Group analytics.
- Report metadata.
- Protected report downloads.
- Batch monitoring.
- Delivery monitoring.

Operational write actions remain restricted.

## 12. Automated System Startup

From the project root, execute:

    .\scripts\start_system.ps1

The startup script validates required local files,
starts or reuses the backend and frontend services,
and verifies application availability.

Dashboard:

    http://127.0.0.1:3000

Backend:

    http://127.0.0.1:8000

Both services remain restricted to local loopback
access.

## 13. Testing and Validation Evidence

| Verification | Passed | Failed |
|---|---:|---:|
| Backend regression | 387 | 0 |
| Frontend integration and security | 51 | 0 |
| Manual dashboard acceptance | 85 | 0 |
| Isolated pipeline regression | 95 | 0 |
| Synthetic financial assertions | 33 | 0 |
| Excel financial cells | 54 | 0 |
| Archived report integrity | 3 | 0 |
| Scheduler recovery verification | 25 | 0 |
| Cold startup integration | 51 | 0 |

Repeated verification suites are listed separately
and must not be counted as additional unique tests.

The backend regression baseline recorded one
dependency compatibility deprecation warning.

## 14. Synthetic End-to-End Results

Fictional test dataset:

- Sales records: 4
- Return records: 3
- Database snapshots: 1

Financial results:

| Metric | LKR |
|---|---:|
| Reporting-day gross sales | 25000 |
| Reporting-day returns | 2500 |
| Reporting-day net revenue | 22500 |
| Previous-day net revenue | 18000 |
| Revenue difference | 4500 |
| Expected versus calculated error | 0 |

All financial amounts above are synthetic.

The completed synthetic batch generated three
archived report artifacts.

All report fingerprints matched.

Database integrity and duplicate snapshot
prevention were verified.

## 15. Scheduler Status

The Windows scheduled task was verified using:

    python -m src.scheduler

Monitoring interval:

Every five minutes.

The scheduler remains in dry-run mode.

Automatic execution is not enabled.

The recorded scheduler recovery tests passed.

## 16. Security and Confidentiality

Implemented safeguards include:

- Server-side API authentication.
- Browser credential protection.
- Read-only reporting API access.
- Report identity verification.
- SHA-256 file integrity verification.
- Invalid request rejection.
- Restricted local service addresses.
- Confidential-file Git exclusions.
- Disabled operational distribution.

Actual company data, credentials, local databases
and operational templates remain outside GitHub.

Pattern audits do not guarantee the absence of
all confidential information.

Manual review and authorized access are required.

## 17. Documentation Deliverables

| Document | Purpose |
|---|---|
| README.md | Project overview |
| docs/ARCHITECTURE.md | System architecture |
| docs/FASTAPI_BACKEND.md | Backend technical guide |
| docs/NEXTJS_FRONTEND.md | Frontend technical guide |
| docs/WHATSAPP_DELIVERY.md | Delivery architecture |
| docs/SUPERVISOR_SETUP.md | Installation guide |
| docs/USER_HANDBOOK.md | Dashboard user guide |
| docs/TESTING_AND_SECURITY.md | Validation and security evidence |
| docs/PROJECT_HANDOVER.md | Final handover record |

## 18. Repository Information

Private GitHub repository:

https://github.com/nvtharindukothalawala-tech/Infinite-BI-Automation-Hub

The repository contains the source code,
configuration-independent implementation,
automated tests and technical documentation.

Operational company files must be provided through
authorized internal channels.

## 19. Expected Business Benefits

The system is designed to support:

- Reduced repetitive reporting activities.
- Improved financial calculation consistency.
- Faster report preparation.
- Centralized management information.
- Improved reporting traceability.
- Earlier detection of validation failures.
- Better maintenance and technical handover.

Actual time savings and financial benefits have not
yet been measured through an operational pilot.

No quantified business savings are claimed.

## 20. Known Limitations

- No live SOP backend connection.
- Manual SOP exports remain necessary.
- Source completeness is not independently verified.
- Business mapping approval remains pending.
- Individual user authentication is not implemented.
- Role-based authorization is not implemented.
- HTTPS deployment is not configured.
- Live Google Sheets publishing is disabled.
- Automatic WhatsApp sending is disabled.
- Operational distribution is not authorized.
- Separate supervisor installation is untested.
- Full Git history secret scanning is outstanding.
- Independent Excel recalculation verification
  remains outstanding.
- Production performance benchmarking is pending.

## 21. Future Development Recommendations

Subject to company approval:

1. Integrate the approved SOP data connector.
2. Validate live source-data completeness.
3. Implement individual user authentication.
4. Introduce role-based access control.
5. Configure secure deployment infrastructure.
6. Implement approved delivery integration.
7. Conduct an authorized operational pilot.
8. Measure reporting efficiency improvements.

These recommendations are outside the completed
local evaluation development scope.

## 22. Supervisor Handover Checklist

Technical delivery:

- Source code available.
- Automated tests available.
- Installation documentation available.
- Dashboard handbook available.
- Security and testing documentation available.
- Automated startup script available.

Supervisor acceptance:

- Repository access approved: Pending.
- Local installation verified: Pending.
- Business configuration approved: Pending.
- Operational data validation approved: Pending.
- Security review completed: Pending.
- Operational deployment authorized: Pending.

## 23. Final Development Conclusion

The implemented reporting pipeline and management
dashboard have passed the recorded development
and synthetic integration testing activities.

The system provides a technical foundation for
automated retail reporting and management analytics.

The current version is suitable for restricted local
evaluation with compatible configuration and
authorized access.

Final repository synchronization remains subject
to the release verification procedure.

Production deployment requires separate approval.

## 24. Handover Acceptance

Prepared by:

Tharindu Kothalawala
Data Analyst Intern

Prepared date:

26 November 2026

Reviewed by:

_____________________________

Supervisor signature:

_____________________________

Acceptance date:

_____________________________

Acceptance status:

Pending supervisor review.
