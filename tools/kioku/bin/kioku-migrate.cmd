@echo off
where py.exe >nul 2>nul
if errorlevel 1 (
    python -X utf8 "%~dp0kioku-migrate" %*
) else (
    py -3 -X utf8 "%~dp0kioku-migrate" %*
)
exit /b %errorlevel%
