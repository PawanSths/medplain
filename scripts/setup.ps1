<#
.SYNOPSIS
  Installs MedPlain in this folder. Safe to run again at any time: your data is not touched.
.PARAMETER Dev
  Also installs the tools needed by scripts\test.ps1.
#>
param([switch]$Dev)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$venv = Join-Path $backend '.venv'
$python = Join-Path $venv 'Scripts\python.exe'

function Stop-Setup([string]$Message) {
    Write-Host ''
    Write-Host "Setup stopped: $Message" -ForegroundColor Yellow
    exit 1
}
function Invoke-Step([string]$Title, [scriptblock]$Command) {
    Write-Host ''
    Write-Host "== $Title"
    & $Command
    if ($LASTEXITCODE -ne 0) { Stop-Setup "'$Title' did not finish (code $LASTEXITCODE). Read the lines above, then see docs\TROUBLESHOOTING.md." }
}
function Get-VersionOf([string]$Exe, [string[]]$Arguments) {
    # Returns the output, or nothing when the program is missing or is only the Microsoft Store shortcut.
    try { $out = & $Exe @Arguments 2>$null; if ($LASTEXITCODE -eq 0) { return "$out".Trim() } } catch { }
    return ''
}

Write-Host 'MedPlain setup'

# The bundled text-reading (OCR) package supports Python up to 3.12, so 3.13 and newer do not work.
$ask = @('-c', 'import sys; print(*sys.version_info[:2], sep=chr(46))')
$base = $null
if ((Get-VersionOf 'py' (@('-3.12') + $ask)) -eq '3.12') { $base = @('py', '-3.12') }
elseif ((Get-VersionOf 'python' $ask) -eq '3.12') { $base = @('python') }
if ((Test-Path $python) -and ((Get-VersionOf $python $ask) -ne '3.12')) {
    Stop-Setup "The folder $venv does not contain a working Python 3.12. Delete that folder and run setup again."
}
if (-not $base -and -not (Test-Path $python)) {
    Stop-Setup "Python 3.12 was not found. Install it with:  winget install Python.Python.3.12`nThen close this window, open a new one and run setup again."
}

$node = Get-VersionOf 'node' @('--version')
if ($node -notmatch '^v(\d+)\.(\d+)') { Stop-Setup "Node.js was not found. Install it with:  winget install OpenJS.NodeJS.LTS`nThen close this window, open a new one and run setup again." }
if ([int]$Matches[1] -lt 22 -or ([int]$Matches[1] -eq 22 -and [int]$Matches[2] -lt 12)) { Stop-Setup "Node.js $node is too old. Version 22.12 or newer is needed. Update it with:  winget upgrade OpenJS.NodeJS.LTS" }
Write-Host "Python 3.12 and Node.js $node found."

if (-not (Test-Path $python)) {
    $exe = $base[0]
    $rest = @($base | Select-Object -Skip 1) + @('-m', 'venv', $venv)
    Invoke-Step 'Creating a private Python environment' { & $exe @rest }
}
$list = 'requirements.txt'
if ($Dev) { $list = 'requirements-dev.txt' }
Invoke-Step 'Installing the server parts (this can take several minutes)' { & $python -m pip install --disable-pip-version-check --quiet -r (Join-Path $backend $list) -c (Join-Path $backend 'constraints.txt') }

Push-Location $frontend
try {
    Invoke-Step 'Installing the page-building tools' { & npm.cmd ci --no-fund --no-audit --loglevel=error }
    Invoke-Step 'Building the pages' { & npm.cmd run build --silent }
    if ($Dev) { Invoke-Step 'Installing the test browser' { & npx.cmd playwright install chromium-headless-shell } }
} finally { Pop-Location }

Write-Host ''
Write-Host 'Setup is complete. Start MedPlain with:' -ForegroundColor Green
Write-Host '  powershell -ExecutionPolicy Bypass -File scripts\start.ps1'
