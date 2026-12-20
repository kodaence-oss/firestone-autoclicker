@echo off
rem Opens the Firestone Autoclicker window. The first start installs what is missing, so it can take a minute.
cd /d "%~dp0"
where py >nul 2>nul && (py firestone.py) || (python firestone.py)
if errorlevel 1 (
    echo.
    echo Something went wrong. If Python is not installed: https://www.python.org/downloads/windows/
    pause
)
