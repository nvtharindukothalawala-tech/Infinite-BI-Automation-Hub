# Infinite BI & Automation Hub
## Supervisor Installation and Configuration Guide

Version: 0.1.0
Organization: Infinite Business Ventures
Prepared by: Tharindu Kothalawala
Date: 26 November 2026
Status: Restricted Local Development

---

## 1. Introduction

Infinite BI & Automation Hub is a local management reporting
and monitoring system designed to automate retail data
processing and management report generation.

The system integrates Python, SQLite, FastAPI and Next.js.

This guide describes installation on an authorized
Windows computer.

The application is currently intended for local evaluation.
Production deployment and operational distribution require
separate company approval.

## 2. System Requirements

Verified development environment:

| Component | Verified version |
|---|---|
| Operating system | Windows |
| Python | 3.13.17 |
| Node.js | 26.13.1 |
| npm | 11.20.0 |
| Git | 2.56.1 |
| FastAPI | 0.165.0 |
| Next.js | 16.4.6 |
| React | 19.3.0 |
| SQLite | Python bundled SQLite |

Recommended evaluation computer:

- 64-bit Windows computer
- 8 GB RAM or more
- 10 GB available disk space
- Internet access for dependency installation
- Microsoft Excel for workbook viewing and recalculation
- Authorized access to the private GitHub repository

Hardware recommendations are provisional and have not
been established through performance benchmarking.

## 3. Repository Access

Private repository:

https://github.com/nvtharindukothalawala-tech/Infinite-BI-Automation-Hub

The supervisor must have authorized repository access.

Open PowerShell and navigate to the preferred installation
directory.

```powershell
git clone https://github.com/nvtharindukothalawala-tech/Infinite-BI-Automation-Hub.git

cd Infinite-BI-Automation-Hub
```

Confirm the repository is accessible:

```powershell
git status -sb
git log -1 --oneline
```

Do not make the repository public.

## 4. Python Environment Setup

From the project root:

```powershell
python --version

python -m venv .venv

.\.venv\Scripts\Activate.ps1

python -m pip install -r requirements.txt

python -m pip check
```

Expected dependency integrity result:

    No broken requirements found.

If virtual environment activation is restricted by company
policy, use the virtual environment Python executable
directly or request assistance from authorized IT staff.

Do not permanently weaken Windows execution policies.

## 5. Frontend Dependency Installation

Verify Node.js and npm:

```powershell
node --version
npm.cmd --version
```

Install dependencies using the committed lock file:

```powershell
Set-Location frontend

npm.cmd ci

npm.cmd audit

Set-Location ..
```

Review dependency audit findings before deployment.
Do not apply forced dependency upgrades without testing.

## 6. Create Required Local Directories

Run from the project root:

```powershell
$directories = @(
    "data/raw",
    "data/incoming",
    "data/archive",
    "data/templates",
    "database",
    "output/reports",
    "output/images",
    "logs",
    "config"
)

foreach ($directory in $directories) {
    New-Item -ItemType Directory `
        -Path $directory `
        -Force | Out-Null
}
```

These directories contain local runtime files.

Actual company datasets, report archives, databases and
operational logs must not be committed to GitHub.

## 7. Configure Local API Credentials

The frontend and backend share a locally configured
API token.

Run the following command from the project root.

```powershell
@"
import secrets
from pathlib import Path

path = Path("frontend/.env.local")

if path.exists():
    raise SystemExit("Environment file already exists.")

token = secrets.token_urlsafe(48)

path.write_text(
    "INFINITE_API_BASE_URL=http://127.0.0.1:8000\n"
    + "INFINITE_REPORT_API_TOKEN=" + token + "\n",
    encoding="utf-8",
)

print("Local environment file created.")
print("API token displayed: NO")
"@ | python -
```

The generated environment file must remain private.

Do not:

- Commit the environment file.
- Share the API token through email or messaging.
- Expose the token using NEXT_PUBLIC variables.
- Store credentials in source code.

Verify Git exclusions:

```powershell
git check-ignore frontend/.env.local
```

The API token protects backend requests from the
server-side frontend.

It is not a replacement for individual user authentication
or role-based authorization.

## 8. Required Business Configuration

The following authorized local files must be supplied:

| File | Purpose |
|---|---|
| config/business_mapping.json | Business entity and group mapping |
| config/excel_report.json | Excel reporting configuration |
| data/templates/daily_update_template.xlsx | Original daily reporting template |

These operational files are not included in the
source-only GitHub installation.

Obtain compatible, approved copies from the authorized
project maintainer or company representative.

Do not create empty placeholder files.

The business mapping must match the reporting entities,
groups and financial layout defined by the reporting
configuration.

A clean installation cannot complete operational report
generation until these files are correctly configured.

## 9. Source Data Requirements

Sales and returns files must be exported manually from
the authorized SOP system.

Required source schemas:

- Sales: standard 26-column export.
- Returns: standard 20-column export.

The following accidental sales export fields are excluded:

- VAT Amount
- Total (incl. VAT)

Source filenames for initial local database loading:

    data/raw/sales.xlsx
    data/raw/returns.xlsx

Files must represent the intended reporting period.

The system cannot independently verify whether the SOP
export includes every operational transaction.

Customer information must remain within authorized
company storage.

## 10. Initial Database Preparation

The SQLite database is created through the existing
database loading module.

After installing compatible mapping configuration and
authorized source files:

```powershell
python -m src.database
```

Only execute this command with approved local data
or fictional evaluation data.

The database loader performs source validation,
business mapping, transaction insertion, financial
reconciliation and duplicate snapshot protection.

Do not manually edit database financial records.

## 11. Build the Frontend

From the project root:

```powershell
Set-Location frontend

npm.cmd run build

Set-Location ..
```

The production-mode build must complete successfully.

The presence of a production build does not mean that
the system is authorized for public deployment.

## 12. Start the Complete System

From the project root:

```powershell
.\scripts\start_system.ps1
```

The startup script:

1. Checks Python and Node.js availability.
2. Checks the local environment file.
3. Checks the frontend production build.
4. Starts the FastAPI backend if required.
5. Starts the Next.js frontend if required.
6. Verifies both services.
7. Opens the management dashboard.

Local addresses:

Dashboard:
http://127.0.0.1:3000

Backend:
http://127.0.0.1:8000

Backend health:
http://127.0.0.1:8000/api/health

To start without automatically opening a browser:

```powershell
.\scripts\start_system.ps1 -NoBrowser
```

The startup script does not execute the reporting
pipeline or enable report distribution.

## 13. Manual Startup Alternative

Backend terminal, from project root:

```powershell
.\.venv\Scripts\Activate.ps1

python scripts/start_backend.py
```

Frontend terminal:

```powershell
cd frontend

npm.cmd run start -- --hostname 127.0.0.1 --port 3000
```

Both services must remain bound to the local loopback
interface.

## 14. Optional Dry-Run Scheduler Configuration

The scheduler is designed to monitor incoming files.

For local evaluation, it must run without the
--execute argument.

A manually initiated dry-run readiness check:

```powershell
python -m src.scheduler
```

Recommended Windows Task Scheduler configuration:

| Setting | Value |
|---|---|
| Task name | InfiniteBI-HourlyReporting |
| Program | Project virtual environment python.exe |
| Arguments | -m src.scheduler |
| Start in | Project root directory |
| Repeat interval | 5 minutes |
| Execution mode | Dry run |

Use Windows Task Scheduler to register this optional
monitoring task under an authorized account.

Do not add --execute without separate operational
approval and validation.

## 15. Local Report Generation Workflow

The system supports manually initiated batch processing.

For authorized local evaluation only:

1. Export the correct sales and returns files.
2. Place the files in data/incoming.
3. Confirm the reporting date and source completeness
   limitations.
4. Validate that the files belong to the intended period.
5. Confirm the batch.
6. Execute the batch processor.
7. Review the generated reports and archived manifest.

Replace the illustrative reporting date below with the
actual intended reporting date.

```powershell
$reportDate = "2026-11-25"

python -m src.dump_detector

python -m src.batch_ready --date $reportDate --confirm

python -m src.batch_processor `
    --date $reportDate `
    --require-confirmation `
    --keep-incoming
```

The keep-incoming option preserves source files for
controlled evaluation.

Do not repeatedly process retained inputs without
reviewing the existing batch history.

Report distribution remains disabled.

## 16. Management Dashboard Modules

The dashboard provides eight modules:

1. Management Overview
2. Revenue Analytics
3. Brand Performance
4. Business Groups
5. Report Center
6. Delivery Center
7. Batch Management
8. System Monitoring

Dashboard operational controls remain disabled.

See NEXTJS_FRONTEND.md for frontend architecture.

## 17. Installation Verification

Backend regression suite:

```powershell
python -m pytest -q
```

Some integration tests require compatible local data
and configuration files. Prefer fictional data in an
isolated testing workspace.

Frontend integration verification:

```powershell
python scripts/verify_frontend.py
```

The frontend verification script requires:

- Both local application servers running.
- Compatible local configuration.
- A completed batch archive.
- Associated database snapshot.
- Generated Excel and PNG report files.

Recorded development baseline:

| Verification | Result |
|---|---|
| Backend regression | 387 passed |
| Frontend security and integration | 51 passed |
| Manual dashboard acceptance | 85 passed |
| Isolated pipeline regression | 95 passed |
| Synthetic financial assertions | 33 passed |
| Scheduler recovery tests | 25 passed |
| Archived report integrity | 3 of 3 passed |

Repeated regression suites are recorded separately.

These results were obtained in the existing development
environment and do not certify a new installation.

## 18. Controlled Shutdown

To stop the dashboard:

1. Open the Next.js console.
2. Press Ctrl+C.
3. Confirm termination if requested.
4. Open the FastAPI console.
5. Press Ctrl+C.

Verify that the application ports are released:

```powershell
Get-NetTCPConnection `
    -LocalPort 3000,8000 `
    -State Listen `
    -ErrorAction SilentlyContinue
```

Do not terminate unrelated Python or Node.js processes.

The dry-run scheduler is separate from the dashboard
and can remain active when both application servers stop.

## 19. Troubleshooting

### Startup script not recognized

Navigate to the project root.

```powershell
.\scripts\start_system.ps1
```

The script is not located inside the frontend directory.

### Python dependencies unavailable

Activate the correct virtual environment and run:

```powershell
python -m pip install -r requirements.txt

python -m pip check
```

### npm not recognized

Confirm Node.js is installed and available in PATH.

Restart PowerShell after installation if necessary.

### Frontend production build missing

Run npm ci and npm run build inside the frontend
directory.

### Backend authentication error

Confirm that frontend/.env.local exists and contains
the expected local configuration.

Restart both services after authorized credential changes.

Never print or share the token.

### Port already occupied

Inspect the existing service using the relevant port.

Do not terminate unknown processes.

### No revenue data available

Verify that a compatible database snapshot has been
loaded and select an available reporting date.

Unavailable data must not be interpreted as zero revenue.

### Report generation failure

Review the batch manifest, input files, business mapping,
report configuration and template compatibility.

Do not manually mark a failed batch as completed.

## 20. Backup and Recovery

Maintain authorized backups of:

- Business mapping configuration.
- Excel reporting configuration.
- Original reporting template.
- SQLite database files.
- Archived source files.
- Completed report archives.

Database backups must be taken using a SQLite-compatible
backup method or during a controlled period when no
process is writing to the database.

Protect all backups according to company data policies.

Do not store operational backups in GitHub.

## 21. Security and Deployment Restrictions

The following restrictions remain active:

- Local loopback access only.
- Server-side API credential protection.
- Dashboard batch execution disabled.
- Report distribution disabled.
- Automatic WhatsApp sending disabled.
- Live Google Sheets publishing disabled.

Remaining production requirements include:

- Individual user authentication.
- Role-based authorization.
- HTTPS deployment.
- Approved live SOP integration.
- Company IT and security review.
- Authorized operational distribution.
- Supervisor acceptance on a separate installation.

This system must not be exposed publicly in its
current configuration.

## 22. Installation Acceptance

Before approving local evaluation, confirm:

- Repository access is authorized.
- Dependencies are installed successfully.
- Local configuration is compatible.
- API credentials are protected.
- Database initialization succeeds.
- Frontend build succeeds.
- Startup script starts both services.
- All eight dashboard modules are available.
- Reports reconcile with authorized source data.
- Operational distribution remains disabled.

## 23. Additional Documentation

- ARCHITECTURE.md
- FASTAPI_BACKEND.md
- NEXTJS_FRONTEND.md
- WHATSAPP_DELIVERY.md

## 24. Handover Status

Development and synthetic integration testing have
been completed for the implemented reporting features.

Installation on a separate supervisor computer remains
subject to verification.

The current release is intended for restricted local
evaluation and internal technical review.


## V2 WhatsApp browser security requirements

This section applies to the V2 WhatsApp account management mode.
It does not authorize production deployment or live message delivery.

V2 uses an explicitly configured local Google Chrome executable
and the Chrome DevTools Protocol (CDP).

Before installing WhatsApp service dependencies on an approved
V2 workstation, verify that Google Chrome is installed and maintained
through the organization's trusted software update process.

From the V2 project root:

```powershell
$chrome = "C:\Program Files\Google\Chrome\Application\chrome.exe"

if (-not (Test-Path -LiteralPath $chrome -PathType Leaf)) {
    throw "An approved local Google Chrome installation is required."
}

$env:PUPPETEER_SKIP_DOWNLOAD = "true"

Push-Location whatsapp-service

try {
    npm.cmd ci

    if ($LASTEXITCODE -ne 0) {
        throw "WhatsApp dependency installation failed."
    }
}
finally {
    Pop-Location
}
```

Use the correct approved absolute Chrome path for the workstation.
Set CHROME_EXECUTABLE_PATH in the private V2 configuration.

The tracked Puppeteer configuration disables automatic browser
downloads by default. The desktop launcher additionally sets
PUPPETEER_SKIP_DOWNLOAD=true for V2 runtime processes.

Do not override this setting, manually download browser binaries
through Puppeteer, enable alternative browser protocols, or disable
the browser sandbox in V2.

Keep report and financial delivery permissions disabled unless
separately authorized for a controlled test.

These controls reduce exposure to browser installation and
alternative protocol execution paths. They do not remove the
underlying dependency vulnerabilities. Outstanding high-severity
audit findings require remediation or formal security acceptance
before production deployment.
