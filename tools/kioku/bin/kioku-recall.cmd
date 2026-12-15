@echo off
where py.exe >nul 2>nul
if errorlevel 1 (
    python -X utf8 "%~dp0kioku-recall" %*
) else (
    py -3 -X utf8 "%~dp0kioku-recall" %*
)
exit /b %errorlevel%
