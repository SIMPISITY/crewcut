@echo off
rem CrewCut: double-click to install or update. Options go to install.py (see the top of that file).
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
echo.
pause
