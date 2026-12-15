@echo off
where py.exe >nul 2>nul
if errorlevel 1 (
    python -X utf8 "%~dp0bisect-hunks.py" %*
) else (
    py -3 -X utf8 "%~dp0bisect-hunks.py" %*
)
exit /b %errorlevel%
