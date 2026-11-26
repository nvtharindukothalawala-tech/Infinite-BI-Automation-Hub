param(
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot

$python = Join-Path $root ".venv\Scripts\python.exe"

$frontend = Join-Path $root "frontend"

$backendScript = Join-Path $root "scripts\start_backend.py"

$environment = Join-Path $frontend ".env.local"

$buildId = Join-Path $frontend ".next\BUILD_ID"

$env:Path = "C:\Program Files\nodejs;$env:Path"

Write-Host "`n=== INFINITE BI & AUTOMATION HUB ===" `
    -ForegroundColor Cyan

Write-Host "Local development startup"

# Validate required files.

foreach ($path in @(
    $python,
    $backendScript,
    $environment,
    $buildId
)) {

    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {

        throw "Required startup file missing: $path"
    }
}

$npm = (Get-Command npm.cmd -ErrorAction Stop).Source

Write-Host "[PASS] Python environment"
Write-Host "[PASS] Node.js environment"
Write-Host "[PASS] Local configuration"
Write-Host "[PASS] Frontend production build"


function Test-Backend {

    try {

        $health = Invoke-RestMethod `
            -Uri "http://127.0.0.1:8000/api/health" `
            -TimeoutSec 5

        return (
            $health.status -eq "healthy" -and
            $health.service -eq "Infinite BI & Automation Hub" -and
            $health.environment -eq "development" -and
            $health.batch_execution_enabled -is [bool] -and
            $health.batch_execution_enabled -eq $false -and
            $health.distribution_enabled -is [bool] -and
            $health.distribution_enabled -eq $false
        )

    } catch {

        return $false
    }
}


function Test-Frontend {

    try {

        $response = Invoke-WebRequest `
            -Uri "http://127.0.0.1:3000/" `
            -UseBasicParsing `
            -TimeoutSec 10

        return (
            $response.StatusCode -eq 200 -and
            $response.Content -match "Infinite BI"
        )

    } catch {

        return $false
    }
}


function Test-PortInUse {

    param([int]$Port)

    $listeners = @(
        Get-NetTCPConnection `
            -LocalPort $Port `
            -State Listen `
            -ErrorAction SilentlyContinue
    )

    return ($listeners.Count -gt 0)
}


function Wait-ServiceReady {

    param(
        [string]$Name,
        [scriptblock]$Check,
        [int]$Attempts = 30
    )

    for ($i = 1; $i -le $Attempts; $i++) {

        if (& $Check) {

            Write-Host "[PASS] $Name ready" `
                -ForegroundColor Green

            return
        }

        Start-Sleep -Seconds 2
    }

    throw "$Name did not become ready. Review its console."
}


# Start or reuse the backend.

Write-Host "`n=== BACKEND STARTUP ==="

if (Test-Backend) {

    Write-Host "Compatible backend already running."

} else {

    if (Test-PortInUse -Port 8000) {

        throw "Port 8000 is occupied by an unverified service."
    }

    Start-Process `
        -FilePath $python `
        -ArgumentList "scripts/start_backend.py" `
        -WorkingDirectory $root

    Wait-ServiceReady `
        -Name "FastAPI backend" `
        -Check { Test-Backend }
}


# Start or reuse the frontend.

Write-Host "`n=== FRONTEND STARTUP ==="

if (Test-Frontend) {

    Write-Host "Compatible frontend already responding."

} else {

    if (Test-PortInUse -Port 3000) {

        throw "Port 3000 is occupied by an unverified service."
    }

    Start-Process `
        -FilePath $npm `
        -ArgumentList "run start -- --hostname 127.0.0.1 --port 3000" `
        -WorkingDirectory $frontend

    Wait-ServiceReady `
        -Name "Next.js frontend" `
        -Check { Test-Frontend }
}


# Final health verification.

if (-not (Test-Backend)) {

    throw "Final backend safety verification failed."
}

if (-not (Test-Frontend)) {

    throw "Final frontend verification failed."
}

Write-Host "`n=== SYSTEM STARTUP SUMMARY ==="

Write-Host "Backend: http://127.0.0.1:8000"
Write-Host "Dashboard: http://127.0.0.1:3000"

Write-Host "Backend health: PASSED"
Write-Host "Frontend availability: PASSED"

Write-Host "Batch execution: DISABLED"
Write-Host "Report distribution: DISABLED"
Write-Host "Scheduler configuration changed: NO"
Write-Host "API credentials displayed: NO"

if (-not $NoBrowser) {

    Start-Process "http://127.0.0.1:3000"
}

Write-Host "`nSYSTEM STARTUP COMPLETED" `
    -ForegroundColor Green
