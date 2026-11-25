# Semi-Automated WhatsApp Delivery System

## Overview

The Infinite BI & Automation Hub implements a human-in-the-loop
report delivery workflow for WhatsApp Desktop.

The system automates report preparation, integrity validation,
delivery registration and readiness notifications while retaining
manual control over WhatsApp sending.

## Architecture

Scheduled Batch Processing
    -> Report Generation
    -> Archived Report Validation
    -> SQLite Delivery Registration
    -> Duplicate Notification Protection
    -> Windows Readiness Notification
    -> Manual WhatsApp Distribution

## Modules

| Module | Responsibility |
|---|---|
| whatsapp_demo.py | Fictional report generation |
| whatsapp_delivery.py | Windows image clipboard |
| report_selector.py | Archived report validation |
| delivery_history.py | SQLite delivery tracking |
| delivery_state.py | Controlled delivery status transitions |
| report_notification.py | Windows readiness notifications |
| scheduler_delivery.py | Scheduler delivery integration |
| scheduler.py | Scheduled batch processing |

## Run the Fictional Demo

python -m src.whatsapp_delivery --demo

Open WhatsApp Desktop, select the TEST group, and press Ctrl + V.
Review the image before manually sending it.

## Validate the Latest Report

python -m src.report_selector

## Register the Latest Report

python -m src.delivery_history --register-latest

## View Delivery History

python -m src.delivery_history --list

## Test Notifications

python -m src.report_notification --show

## Test Scheduler Delivery Integration

python -m src.scheduler_delivery

## Delivery States

- PENDING: Approved report awaiting preparation.
- PREPARED: Report prepared for manual sending.
- SENT: Sending manually confirmed by the operator.
- BLOCKED: Distribution is not approved.

## Safety Controls

- SHA256 image integrity verification.
- Report date and database snapshot validation.
- Duplicate delivery registration protection.
- Duplicate notification protection.
- Explicit manual sending confirmation.
- Notification failure isolation.
- No automatic WhatsApp messages.
- Development-only report distribution blocked.
- Company data and generated reports excluded from Git.

## Testing

Verified on 25 November 2026:

- 234 automated regression tests passed.
- 8 scheduler delivery integration tests passed.
- 10 manual delivery state checks passed.
- Windows clipboard integrity verified.
- WhatsApp image pasting verified using fictional data.

## Current Limitations

- Actual company report copying is not enabled.
- Operator-facing delivery confirmation requires frontend integration.
- Source data completeness is not independently verified.
- SOP export capture timestamp is unavailable.
- The Windows scheduled task remains in dry-run mode.
- Notification launch does not prove the user viewed it.
- Manual sending confirmation does not prove recipient delivery.

## Design Decision

Experimental Pywinauto-based WhatsApp interface automation was
discontinued because of inconsistent accessibility controls.

The clipboard-based approach reduces complexity, avoids unofficial
messaging integrations and requires no additional paid software.

## Future Development

- FastAPI backend endpoints.
- Next.js WhatsApp Delivery Center.
- Report preview and download.
- Approved report clipboard copying.
- Manual delivery confirmation interface.
- Final production validation and deployment.
