# Infinite BI & Automation Hub
## Testing and Security Documentation

Organization: Infinite Business Ventures
Prepared by: Tharindu Kothalawala
Version: 0.1.0
Date: 26 November 2026
Status: Restricted Local Evaluation

## 1. Testing Objectives

The system was tested to verify:

- Data ingestion accuracy.
- Source schema validation.
- Financial calculation accuracy.
- Database integrity.
- Duplicate snapshot prevention.
- Transaction rollback.
- Report generation accuracy.
- Report file integrity.
- Backend API authentication.
- Frontend functionality.
- Scheduler recovery.
- Operational safety restrictions.

## 2. Testing Environment

Verified environment:

- Windows
- Python 3.13.17
- Node.js 26.13.1
- npm 11.20.0
- FastAPI 0.165.0
- Next.js 16.4.6
- React 19.3.0
- SQLite
- pytest
- HTTPX
- openpyxl
- Pillow

Python dependency integrity verification completed
with no broken requirements.

## 3. Backend Regression Testing

Recorded results:

- Passed: 387
- Failed: 0
- Deprecation warnings: 1

The regression suite covers ingestion, cleaning,
mapping, databases, financial calculations, report
generation, scheduling and backend API functionality.

The existing HTTPX and Starlette compatibility
deprecation warning should be reviewed during
future dependency maintenance.

## 4. Frontend Integration and Security Testing

Recorded results:

- Passed: 51
- Failed: 0

The verification suite passed in development mode,
production mode and after automated cold startup.

Verified areas:

- All eight management dashboard routes.
- Safe handling of unknown routes.
- Browser-side API credential protection.
- Backend authentication requirements.
- Operational safety restrictions.
- Report file integrity.
- Invalid request rejection.
- Git repository protection.

The same verification suite was repeated in multiple
runtime configurations.

## 5. Manual Dashboard Acceptance

Recorded results:

- Passed: 85

Verified dashboard functionality included:

- Revenue filters and date selection.
- Brand performance visualization.
- Business group analytics.
- Report preview and downloads.
- Delivery monitoring.
- Batch management.
- System monitoring.
- Responsive layouts.
- Loading and error handling.

## 6. Isolated Pipeline Regression

An isolated workspace was created from the committed
source code.

Actual company datasets, operational databases and
credentials were excluded.

Fictional sales and returns files were generated for
controlled integration testing.

Recorded results:

- Passed: 95
- Failed: 0
- Execution time: 38.15 seconds

These tests repeated selected existing regression tests.

## 7. Synthetic Financial Reconciliation

Synthetic test records:

- Sales records: 4
- Returns records: 3

Expected and calculated financial results:

| Metric | Expected LKR | Calculated LKR |
|---|---:|---:|
| Reporting-day gross sales | 25000 | 25000 |
| Reporting-day returns | 2500 | 2500 |
| Reporting-day net revenue | 22500 | 22500 |
| Previous-day gross sales | 20000 | 20000 |
| Previous-day returns | 2000 | 2000 |
| Previous-day net revenue | 18000 | 18000 |
| Revenue difference | 4500 | 4500 |

All figures in this section are fictional.

Automated financial assertions:

- Passed: 33
- Failed: 0

The verification included brand totals, group totals,
daily comparisons, database integrity and report
safety metadata.

Expected versus calculated financial difference:

LKR 0.00

These results establish correctness for the tested
synthetic scenario.

They do not establish completeness or accuracy of
all actual operational source data.

## 8. Database Integrity

Verified database controls:

- SQLite integrity checks.
- Foreign key validation.
- Transaction rollback.
- Duplicate transaction protection.
- Duplicate snapshot prevention.
- Financial reconciliation.
- Separate snapshot storage.

The complete synthetic batch retained one database
snapshot after repeated loading.

Synthetic database verification:

- Snapshots: 1
- Sales records: 4
- Returns records: 3
- Foreign key violations: 0
- Integrity result: OK

## 9. Excel Report Verification

Generated report formats:

- Formula-based Excel workbook.
- Values-only Excel workbook.

Verified results:

- Financial cells: 54
- Preserved formulas: 32
- Values workbook formulas: 0
- Subtotal reconciliation: Passed
- Grand total reconciliation: Passed
- Development metadata: Passed
- Original template integrity: Passed

The formula workbook preserves Excel expressions
and requests recalculation when opened.

Formula expressions and values-only results were
verified programmatically.

Independent visual confirmation of all Excel
recalculated results remains outstanding.

## 10. PNG Report Verification

The complete synthetic batch generated a PNG report.

Verified results:

- Image format: PNG
- Width: 1600 pixels
- Height: 1900 pixels
- Image integrity: Passed
- Report fingerprint: Matched

The image represents the reconciled management
report layout.

## 11. Complete Batch Integration

The end-to-end synthetic batch verified:

- Incoming file detection.
- Batch confirmation.
- Source validation.
- Source file archiving.
- Database processing.
- Duplicate snapshot prevention.
- Revenue calculation.
- Excel report generation.
- PNG report generation.
- Report archiving.
- Manifest generation.

Final batch status: COMPLETED

Archived report verification:

- Formula workbook: Passed
- Values workbook: Passed
- PNG report: Passed

All three archived report fingerprints matched.

Operational report distribution was not requested.

## 12. Scheduler and Recovery Testing

Recorded results:

- Passed: 25
- Failed: 0
- Execution time: 35.96 seconds

Verified scenarios included:

- Empty incoming directories.
- Missing sales or returns files.
- Recent and unstable files.
- Missing batch confirmation.
- Modified source files.
- Invalid confirmation information.
- Existing processing locks.
- Report-generation failure.
- Incoming file preservation.
- Sri Lanka date boundaries.
- Duplicate notification prevention.
- Simulated notification failures.
- Failed batch handling.

External notification and subprocess actions were
mocked during relevant tests.

## 13. Windows Scheduler Configuration

Verified scheduled task:

InfiniteBI-HourlyReporting

Configuration:

- Module: src.scheduler
- Interval: Every five minutes
- Execution mode: Dry run
- Automatic execution flag: Absent
- Last observed execution result: 0

The scheduler monitors readiness.

It does not automatically execute reporting batches
in the current configuration.

## 14. Startup and Shutdown Verification

The automated startup script was tested for:

- Python environment availability.
- Node.js environment availability.
- Local configuration availability.
- Production build availability.
- Existing-service detection.
- Automatic backend startup.
- Automatic frontend startup.
- Backend health verification.
- Frontend availability.

Cold startup was followed by 51 successful frontend
integration and security checks.

Controlled shutdown confirmed that both application
ports were released.

The scheduler remained active in dry-run mode.

## 15. API Security Controls

Implemented backend controls include:

- Server-side API token authentication.
- API token length validation.
- Constant-time token comparison.
- Rejection of missing credentials.
- Rejection of invalid credentials.
- Restricted trusted hosts.
- Read-only database access for reporting endpoints.
- Disabled operational write actions.
- Response cache restrictions.
- Security response headers.

The API token is shared between authorized local
backend and frontend services.

It is not individual user authentication.

## 16. Frontend Security Controls

Implemented controls include:

- Server-side API communication.
- Runtime response schema validation.
- Restricted local backend address.
- Browser credential protection.
- Report identity validation.
- Report fingerprint verification.
- Restricted report request parameters.
- Path traversal protection.
- Arbitrary URL rejection.
- Cross-site report request rejection.
- Untrusted report request host rejection.

The local frontend does not currently implement
individual user login or role-based authorization.

Users with access to the trusted local computer
may access dashboard information.

## 17. Report Integrity Controls

Report files are associated with completed batch
manifests and database snapshots.

Verification includes:

- Expected report identity.
- Expected filename.
- Expected file size.
- SHA-256 fingerprint.
- Archive path restrictions.
- Excel workbook validation.
- PNG image validation.

Reports failing integrity checks must not be
distributed.

## 18. Confidential Data Protection

The following files must remain outside GitHub:

- Actual company sales and returns files.
- Customer contact details.
- Local operational databases.
- Generated operational reports.
- Company reporting templates.
- Operational configuration files.
- Environment credentials.
- Operational logs and backups.

Repository exclusion rules and confidential-file
pattern audits were verified during development.

Pattern scanning does not guarantee the absence of
all confidential information.

Manual content review and authorized repository
access remain necessary.

Full Git history secret scanning has not been
completed.

## 19. Operational Safety Restrictions

The following remain disabled:

- Dashboard-triggered batch execution.
- Automatic report distribution.
- Dashboard delivery preparation.
- Dashboard delivery confirmation.
- Automatic WhatsApp sending.
- Live Google Sheets publishing.

Current report status:

DEVELOPMENT ONLY

Source completeness:

NOT VERIFIED

Business approval:

Pending.

## 20. Consolidated Testing Record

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

Some verification suites overlap.

These results must not be combined and presented
as a count of unique automated tests.

## 21. Remaining Production Requirements

Before authorized production deployment:

- Complete individual user authentication.
- Implement role-based authorization.
- Configure approved HTTPS deployment.
- Obtain company IT and security approval.
- Verify live SOP integration requirements.
- Validate operational source completeness.
- Confirm approved business mappings.
- Complete authorized distribution integration.
- Complete installation acceptance on a separate
  supervisor computer.
- Perform broader security and performance testing.

## 22. Final Testing Conclusion

The implemented reporting pipeline, management
dashboard and local startup workflow have passed
the recorded development verification activities.

Synthetic financial results reconciled without
discrepancies.

Generated report artifacts passed integrity checks.

The system is suitable for restricted local
evaluation, subject to authorized access and
compatible local configuration.

This document is not a production security
certification or authorization for public deployment.
