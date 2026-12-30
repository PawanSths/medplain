<#
.SYNOPSIS
  For developers: starts the server and the Vite page server, which reloads pages as you edit them.
  Restart this script after changing Python files. Press Ctrl+C to stop both.
#>
param([ValidateRange(1, 65535)][int]$Port = 8000)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root 'backend\.venv\Scripts\python.exe'
if (-not (Test-Path $python) -or -not (Test-Path (Join-Path $root 'frontend\node_modules'))) {
    Write-Host 'Run scripts\setup.ps1 -Dev first.' -ForegroundColor Yellow
    exit 1
}
$oldPort, $oldApi = $env:MEDPLAIN_PORT, $env:MEDPLAIN_API
$env:MEDPLAIN_PORT = "$Port"
$env:ORT_DISABLE_TELEMETRY = '1'  # the OCR library must not send usage data
$env:MEDPLAIN_API = "http://127.0.0.1:$Port"
$server = Start-Process -FilePath $python -ArgumentList '-m', 'app' -WorkingDirectory (Join-Path $root 'backend') -NoNewWindow -PassThru
Push-Location (Join-Path $root 'frontend')
try { & npm.cmd run dev }
finally {
    Pop-Location
    if (-not $server.HasExited) { Stop-Process -Id $server.Id -Force }
    $env:MEDPLAIN_PORT, $env:MEDPLAIN_API = $oldPort, $oldApi
}
