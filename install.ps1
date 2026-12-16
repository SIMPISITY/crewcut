<#
CrewCut installer for Windows. Double-click INSTALL.cmd, or run in PowerShell:

    powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1 [options]

It installs what is missing with winget (Git, Python 3.12, Node.js LTS, FFmpeg), then runs install.py, which does the
rest. Options are passed to install.py: --skills core|none, --with-earshot, --no-claude-md, --no-deps, --check,
--uninstall. Safe to run again to update.
#>
$ErrorActionPreference = 'Continue'
$Repo = Split-Path -Parent $MyInvocation.MyCommand.Path

function Update-SessionPath {
    $machine = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $user = [Environment]::GetEnvironmentVariable('Path', 'User')
    $env:Path = "$machine;$user;$env:LOCALAPPDATA\Microsoft\WinGet\Links"
}

function Test-Command([string]$Name) { return [bool](Get-Command $Name -ErrorAction SilentlyContinue) }

function Install-Program([string]$Id, [string]$What) {
    if (-not (Test-Command 'winget')) {
        Write-Host "   ! $What is missing and winget is not available: install it by hand, then run this again." -ForegroundColor Yellow
        return
    }
    Write-Host "   installing $What with winget (Windows may ask for permission)..."
    winget install --id $Id -e --silent --accept-package-agreements --accept-source-agreements | Out-Host
    Update-SessionPath
}

function Find-Python {
    # The Microsoft Store "python" alias does not run anything, so each candidate is actually tried.
    foreach ($c in @(@('py', '-3'), @('python'), @('python3'))) {
        if (-not (Test-Command $c[0])) { continue }
        $cmd = $c[0]; $pre = @($c | Select-Object -Skip 1)
        $ok = & $cmd @pre -c "import sys; print(int(sys.version_info >= (3, 10)))" 2>$null
        if ($LASTEXITCODE -eq 0 -and "$ok".Trim() -eq '1') { return , @($c) }
    }
    return $null
}

Write-Host 'CrewCut for Windows' -ForegroundColor Cyan
Write-Host ''
Write-Host '== Programs'
if (Test-Command 'git') { Write-Host '   git: found' } else { Install-Program 'Git.Git' 'Git' }
$nodeMajor = 0
if (Test-Command 'node') { $nodeMajor = [int]((node --version) -replace '^v(\d+).*', '$1') }
if ($nodeMajor -ge 22) { Write-Host "   node: $(node --version)" }
elseif ($nodeMajor -gt 0) {
    Write-Host "   node $(node --version) is too old for HyperFrames (needs 22 or newer): updating to the current LTS"
    if (Test-Command 'winget') {
        winget upgrade --id OpenJS.NodeJS.LTS -e --silent --accept-package-agreements --accept-source-agreements | Out-Host
        if ($LASTEXITCODE -ne 0) { Install-Program 'OpenJS.NodeJS.LTS' 'Node.js LTS' }
        Update-SessionPath
    } else { Write-Host '   ! Install the current Node.js LTS from https://nodejs.org, then run this again.' -ForegroundColor Yellow }
}
else { Install-Program 'OpenJS.NodeJS.LTS' 'Node.js LTS' }
if (Test-Command 'ffmpeg') { Write-Host '   ffmpeg: found' } else { Install-Program 'Gyan.FFmpeg' 'FFmpeg' }
$py = Find-Python
if (-not $py) {
    Install-Program 'Python.Python.3.12' 'Python 3.12'
    $py = Find-Python
}
if (-not $py) {
    Write-Host '   ! Python 3.10 or newer was not found. Install it from python.org (tick "Add to PATH"), then run this again.' -ForegroundColor Yellow
    exit 1
}

$cmd = $py[0]; $pre = @($py | Select-Object -Skip 1)
$env:PYTHONUTF8 = '1'
& $cmd @pre (Join-Path $Repo 'install.py') @args
exit $LASTEXITCODE
