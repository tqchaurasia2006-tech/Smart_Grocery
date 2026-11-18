@echo off
title Smart Grocery Test Runner
setlocal enabledelayedexpansion

cd /d "%~dp0"

echo ======================================================================
echo Smart Grocery - Automated Unit and Integration Test Runner
echo ======================================================================
echo.

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m unittest discover -s tests -p "test_*.py" -v
) else if exist "Smart_Grocery\.venv\Scripts\python.exe" (
    "Smart_Grocery\.venv\Scripts\python.exe" -m unittest discover -s tests -p "test_*.py" -v
) else (
    python -m unittest discover -s tests -p "test_*.py" -v
)

echo.
echo ======================================================================
echo Tests complete. Press any key to close.
echo ======================================================================
pause
