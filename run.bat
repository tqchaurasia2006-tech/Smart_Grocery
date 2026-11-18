@echo off
title Smart Grocery POS
setlocal enabledelayedexpansion

cd /d "%~dp0"

:: Check for virtual environment in .venv
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" main.py %*
) else if exist "Smart_Grocery\.venv\Scripts\python.exe" (
    "Smart_Grocery\.venv\Scripts\python.exe" main.py %*
) else (
    echo [WARNING] Virtual environment not detected at .venv. Using system Python...
    python main.py %*
)

if %ERRORLEVEL% neq 0 (
    echo.
    echo Application exited with code %ERRORLEVEL%.
    pause
)
