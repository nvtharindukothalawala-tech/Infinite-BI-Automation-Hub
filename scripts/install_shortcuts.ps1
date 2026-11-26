$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot

$desktop = [Environment]::GetFolderPath("Desktop")

$pythonw = Join-Path $root ".venv\Scripts\pythonw.exe"

$launcher = Join-Path $root "scripts\desktop_launcher.py"

foreach ($path in @($pythonw, $launcher)) {

    if (-not (Test-Path -LiteralPath $path)) {

        throw "Required file missing: $path"
    }
}

$shell = New-Object -ComObject WScript.Shell

$shortcuts = @(
    @{
        Name = "Start Infinite BI"
        Action = "start"
        Icon = 137
    },
    @{
        Name = "Stop Infinite BI"
        Action = "stop"
        Icon = 28
    }
)

foreach ($item in $shortcuts) {

    $path = Join-Path $desktop "$($item.Name).lnk"

    $shortcut = $shell.CreateShortcut($path)

    $shortcut.TargetPath = $pythonw

    $shortcut.Arguments = "`"$launcher`" $($item.Action)"

    $shortcut.WorkingDirectory = $root

    $shortcut.Description = "$($item.Name) silently"

    $shortcut.IconLocation = "$env:SystemRoot\System32\shell32.dll,$($item.Icon)"

    $shortcut.Save()

    Write-Host "[PASS] $($item.Name)"
}

Write-Host "DESKTOP SHORTCUTS CREATED"
