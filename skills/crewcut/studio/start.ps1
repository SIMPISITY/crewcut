# Starts CrewCut Studio in the background (if it is not already running) and prints its URL.
# A thin wrapper: the work is done by `python tools/crew.py open`. Extra arguments pass through, e.g. -- --port 4799
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File start.ps1 [--port N] [--home DIR]
$ErrorActionPreference = 'Stop'
$studio = Split-Path -Parent $MyInvocation.MyCommand.Path
$crew = Join-Path (Split-Path -Parent $studio) 'tools\crew.py'
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) { $py = Get-Command py -ErrorAction SilentlyContinue }
if (-not $py) { Write-Output 'Python 3.10 or newer is needed (python or py on PATH).'; exit 1 }
& $py.Source $crew open @args
exit $LASTEXITCODE
