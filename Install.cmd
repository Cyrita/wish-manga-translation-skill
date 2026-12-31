@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
    python -B bootstrap.py
) else (
    py -3 -B bootstrap.py
)
set result=%errorlevel%
pause
exit /b %result%
