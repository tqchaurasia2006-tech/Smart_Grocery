@echo off
title Smart Grocery Builder
setlocal enabledelayedexpansion

cd /d "%~dp0"

echo ======================================================================
echo Smart Grocery - Standalone Executable Packaging Pipeline
echo ======================================================================
echo.
echo This script runs all automated tests and compiles the application into
echo a standalone Windows desktop executable (dist\SmartGrocery\SmartGrocery.exe).
echo.
echo You can run this whenever you are ready to distribute or freeze the app.
echo.

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" build_app.py
) else if exist "Smart_Grocery\.venv\Scripts\python.exe" (
    "Smart_Grocery\.venv\Scripts\python.exe" build_app.py
) else (
    python build_app.py
)

echo.
echo ======================================================================
echo Build pipeline finished. Press any key to close.
echo ======================================================================
pause
