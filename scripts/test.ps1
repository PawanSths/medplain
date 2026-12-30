<#
.SYNOPSIS
  Runs the checks. Without options it runs the backend and frontend groups.
.PARAMETER Backend
  Lint, type check and the Python tests (includes OCR tests, about two minutes).
.PARAMETER Frontend
  Lint, type check and the component tests.
.PARAMETER E2E
  Builds the pages and runs the browser journeys on throwaway data.
.PARAMETER Live
  Tests that contact MedlinePlus and openFDA. They send only fixed search words.
#>
param([switch]$Backend, [switch]$Frontend, [switch]$E2E, [switch]$Live)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root 'backend\.venv\Scripts\python.exe'
if (-not ($Backend -or $Frontend -or $E2E -or $Live)) { $Backend = $true; $Frontend = $true }
$failed = New-Object System.Collections.Generic.List[string]

function Invoke-Check([string]$Name, [string]$Folder, [scriptblock]$Command) {
    Write-Host ''
    Write-Host "== $Name"
    Push-Location (Join-Path $root $Folder)
    try { & $Command; if ($LASTEXITCODE -ne 0) { $failed.Add($Name) } }
    catch { Write-Host $_.Exception.Message; $failed.Add($Name) }
    finally { Pop-Location }
}

if ($Backend) {
    Invoke-Check 'Python lint' 'backend' { & $python -m ruff check app tests }
    Invoke-Check 'Python types' 'backend' { & $python -m mypy }
    Invoke-Check 'Python tests' 'backend' { & $python -m pytest -q -m 'not live' }
}
if ($Frontend) {
    Invoke-Check 'Frontend lint' 'frontend' { & npm.cmd run lint --silent }
    Invoke-Check 'Frontend types' 'frontend' { & npm.cmd run typecheck --silent }
    Invoke-Check 'Frontend tests' 'frontend' { & npm.cmd run test --silent }
}
if ($E2E) {
    Invoke-Check 'Frontend build' 'frontend' { & npm.cmd run build --silent }
    Invoke-Check 'Browser journeys' 'frontend' { & npm.cmd run e2e --silent }
}
if ($Live) { Invoke-Check 'Live source tests' 'backend' { & $python -m pytest -q -m live } }

Write-Host ''
if ($failed.Count) { Write-Host "Failed: $($failed -join ', ')" -ForegroundColor Yellow; exit 1 }
Write-Host 'All selected checks passed.' -ForegroundColor Green
