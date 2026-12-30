<#
.SYNOPSIS
  Starts MedPlain on this computer and opens it in your browser. Press Ctrl+C to stop it.
.PARAMETER Port
  The port to use. Default: MEDPLAIN_PORT from the environment or .env file, otherwise 8000.
.PARAMETER NoBrowser
  Do not open the browser.
#>
param([ValidateRange(0, 65535)][int]$Port = 0, [switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$python = Join-Path $backend '.venv\Scripts\python.exe'

function Test-MedPlain([string]$Url) {
    try { return (Invoke-RestMethod -Uri "$Url/api/health" -TimeoutSec 3).status -eq 'ok' } catch { return $false }
}

if (-not (Test-Path $python) -or -not (Test-Path (Join-Path $root 'frontend\dist\index.html'))) {
    Write-Host 'MedPlain is not installed yet. Run this first:' -ForegroundColor Yellow
    Write-Host '  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1'
    exit 1
}
if ($Port -eq 0) {
    $Port = 8000
    $envFile = Join-Path $root '.env'
    if ($env:MEDPLAIN_PORT) { $Port = [int]$env:MEDPLAIN_PORT }
    elseif ((Test-Path $envFile) -and ((Get-Content $envFile -Raw) -match '(?m)^\s*MEDPLAIN_PORT\s*=\s*(\d+)')) { $Port = [int]$Matches[1] }
}
$url = "http://127.0.0.1:$Port"

# Try to open the port ourselves: this also notices ports that Windows has reserved.
$probe = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Loopback, $Port)
$probe.ExclusiveAddressUse = $true
try { $probe.Start(); $probe.Stop() }
catch {
    if (Test-MedPlain $url) {
        Write-Host "MedPlain is already running at $url"
        if (-not $NoBrowser) { Start-Process $url }
        exit 0
    }
    Write-Host "Port $Port is used by another program. Choose another port, for example:" -ForegroundColor Yellow
    Write-Host '  powershell -ExecutionPolicy Bypass -File scripts\start.ps1 -Port 8010'
    exit 1
}

$previous = $env:MEDPLAIN_PORT
$env:MEDPLAIN_PORT = "$Port"
$env:ORT_DISABLE_TELEMETRY = '1'  # the OCR library must not send usage data
$server = Start-Process -FilePath $python -ArgumentList '-m', 'app' -WorkingDirectory $backend -NoNewWindow -PassThru
$null = $server.Handle  # keeps the exit code available after the process ends
try {
    $limit = (Get-Date).AddSeconds(90)
    while (-not (Test-MedPlain $url)) {
        if ($server.HasExited) { Write-Host "MedPlain stopped while starting (code $($server.ExitCode)). Read the lines above, then see docs\TROUBLESHOOTING.md." -ForegroundColor Yellow; exit 1 }
        if ((Get-Date) -gt $limit) { Write-Host 'MedPlain did not answer within 90 seconds. See docs\TROUBLESHOOTING.md.' -ForegroundColor Yellow; exit 1 }
        Start-Sleep -Milliseconds 400
    }
    Write-Host ''
    Write-Host "MedPlain is ready: $url" -ForegroundColor Green
    Write-Host 'Keep this window open while you use it. Press Ctrl+C to stop.'
    if (-not $NoBrowser) { Start-Process $url }
    while (-not $server.HasExited) { Start-Sleep -Milliseconds 500 }
} finally {
    if (-not $server.HasExited) { Stop-Process -Id $server.Id -Force }
    $env:MEDPLAIN_PORT = $previous
}
