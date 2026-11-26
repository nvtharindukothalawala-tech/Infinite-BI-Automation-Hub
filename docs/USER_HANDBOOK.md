# Infinite BI & Automation Hub
## Management Dashboard User Handbook

Organization: Infinite Business Ventures
Prepared by: Tharindu Kothalawala
Version: 0.1.0
Status: Restricted Local Evaluation

## 1. Purpose

Infinite BI & Automation Hub provides a centralized
interface for monitoring retail revenue, business
performance, management reports and system operations.

The dashboard is designed to reduce manual reporting
effort and improve access to management information.

## 2. Starting the Dashboard

Open PowerShell in the main project directory.

Run:

    .\scripts\start_system.ps1

The system starts the backend and frontend services
and opens the management dashboard.

Dashboard address:

    http://127.0.0.1:3000

For initial installation, refer to SUPERVISOR_SETUP.md.

## 3. Management Overview

Route: /

The overview provides a summary of the latest available
reporting information.

Main indicators:

- Gross sales
- Returns
- Net revenue
- Previous-day revenue
- Revenue difference
- Data freshness
- Latest reporting context

Net revenue is calculated as gross sales minus returns.

Unavailable information must not be interpreted as zero.

## 4. Revenue Analytics

Route: /revenue

Use this module to analyze daily revenue performance.

Operating instructions:

1. Select a database snapshot.
2. Select an available reporting date.
3. Review gross sales and returns.
4. Review net revenue.
5. Compare against the previous recorded day.
6. Review the revenue difference.

Revenue comparisons are based on available reporting-day
records against the full recorded previous day.

This is not necessarily a same-hour comparison.

## 5. Brand Performance

Route: /brands

This module provides brand-level revenue analysis.

Available features:

- Brand revenue ranking
- Sector filtering
- Brand search
- Sorting
- Daily revenue comparison
- Brand contribution analysis

Use this module to identify stronger and weaker
performing brands within the selected reporting context.

Always review data freshness before making decisions.

## 6. Business Groups

Route: /groups

This module presents business sector and subgroup
performance.

Available features:

- Fashion performance
- Non-Fashion performance
- Business subgroup analysis
- Revenue comparison
- Group reconciliation

Some business groups overlap.

Do not add overlapping subgroup totals together.

Use GRAND TOTAL for the reconciled overall amount.

## 7. Report Center

Route: /reports

The Report Center provides access to archived reports.

Available report formats:

- Formula-based Excel workbook
- Values-only Excel workbook
- PNG management report

Operating instructions:

1. Open the Report Center.
2. Select an available reporting date.
3. Review report metadata.
4. Confirm the report identity.
5. Preview the PNG report.
6. Use zoom controls when necessary.
7. Download the required report format.

The formula workbook preserves Excel calculations.

The values workbook contains verified numerical values
without formulas.

The PNG report provides a visual management summary.

All current reports are marked DEVELOPMENT ONLY.

Reports must not be distributed without authorization.

## 8. Delivery Center

Route: /deliveries

The Delivery Center monitors report delivery records.

Available status categories:

- BLOCKED
- PENDING
- PREPARED
- SENT

These categories represent recorded delivery states.

A launched notification does not prove that a message
was delivered.

Delivery preparation and confirmation controls remain
disabled in the current dashboard.

Automatic WhatsApp sending is not enabled.

## 9. Batch Management

Route: /batches

The Batch Management module monitors incoming data
readiness and archived processing history.

Available information:

- Incoming file count
- Batch readiness
- Confirmation status
- Processing lock status
- Completed batch history
- Database snapshot association
- Archived report association

Common readiness conditions:

EMPTY:
No incoming batch is available.

WAITING_FOR_PAIR:
The required sales and returns pair is incomplete.

WAITING_CONFIRMATION:
The source files require batch confirmation.

READY:
The batch has passed readiness checks.

LOCKED:
Processing is blocked by an existing lock.

REVIEW_REQUIRED:
The batch requires manual investigation.

The dashboard does not execute batches automatically.

Authorized manual processing is described in
SUPERVISOR_SETUP.md.

## 10. System Monitoring

Route: /system

Use this module to review application health.

Available information:

- Backend availability
- Analytics database availability
- Delivery database availability
- Required directory availability
- Snapshot history
- Incoming batch readiness
- Report archive availability
- Operational safety restrictions

If a resource is unavailable, investigate the cause
before processing new reports.

Do not interpret an unavailable resource as healthy.

## 11. Daily Operating Procedure

1. Start the local application.
2. Review System Monitoring.
3. Obtain authorized SOP sales and returns exports.
4. Verify the source files and reporting period.
5. Place the approved files in the incoming directory.
6. Confirm and process the batch using the authorized
   local procedure.
7. Review the completed batch record.
8. Check revenue and brand performance.
9. Verify generated report totals.
10. Review the Report Center.
11. Obtain approval before any external distribution.

The Windows scheduler currently monitors incoming
files every five minutes in dry-run mode.

It does not automatically process operational batches.

## 12. Understanding Financial Indicators

Gross sales:
Total recorded Sales Amount.

Returns:
Total recorded return Sale Amount.

Net revenue:
Gross sales minus returns.

Revenue difference:
Reporting-day net revenue minus previous-day net revenue.

A positive difference indicates higher recorded revenue.

A negative difference indicates lower recorded revenue.

These values must be interpreted alongside source data
completeness and reporting time.

## 13. Data Freshness and Limitations

The system displays available information from
imported database snapshots.

It does not currently receive a live SOP data feed.

The latest recorded transaction time is not necessarily
the time when the source export was created.

Export completeness has not been independently verified.

Management users should confirm these limitations
before making operational decisions.

## 14. Responsive Dashboard

The dashboard supports desktop, tablet and mobile
browser layouts.

On smaller screens:

- Open the mobile navigation menu.
- Select the required dashboard module.
- Scroll wide tables horizontally when necessary.
- Use the report preview zoom controls.

The current system is accessible through the local
computer only.

Responsive design does not enable remote access.

## 15. Common Issues

Dashboard unavailable:

Check that both application services are running.

No revenue information:

Check the database snapshot and reporting date.

Report unavailable:

Check the selected date and completed batch archive.

Batch not ready:

Review the incoming files and confirmation status.

Report integrity error:

Do not distribute the report. Contact the maintainer.

Authentication error:

Restart the authorized local services and ask the
maintainer to review the API configuration.

Do not share API credentials.

## 16. Controlled Shutdown

To stop the application:

1. Open the Next.js console.
2. Press Ctrl+C.
3. Open the FastAPI console.
4. Press Ctrl+C.

The scheduler is a separate monitoring service.

Do not terminate unrelated application processes.

## 17. Confidentiality and Security

The system processes internal business information.

Users must not:

- Upload company datasets to public repositories.
- Share customer contact information.
- Share local API credentials.
- Distribute development reports without approval.
- Enable automatic batch execution without authorization.
- Enable automatic WhatsApp sending without approval.
- Expose the current application to public networks.

## 18. Current System Restrictions

The following remain disabled or unavailable:

- Dashboard-triggered batch execution
- Automatic report distribution
- Automatic WhatsApp sending
- Live Google Sheets publishing
- Live SOP data integration

Individual user authentication, role-based authorization
and HTTPS deployment remain future requirements.

## 19. Support and Documentation

Refer to:

- SUPERVISOR_SETUP.md
- ARCHITECTURE.md
- FASTAPI_BACKEND.md
- NEXTJS_FRONTEND.md
- WHATSAPP_DELIVERY.md

Contact the authorized project maintainer for technical
assistance.

## 20. Usage Status

The current system is intended for restricted local
evaluation and internal technical review.

Production use requires separate company approval.
