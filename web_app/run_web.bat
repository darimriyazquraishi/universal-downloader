@echo off
setlocal enabledelayedexpansion
title Universal Downloader Web Service

echo ========================================================
echo         UNIVERSAL DOWNLOADER - ASTRO + FASTAPI
echo ========================================================
echo.

set "SCRIPT_DIR=%~dp0"
set "PROJECT_ROOT=%SCRIPT_DIR%..\.."
set "PYTHON_EXE=%PROJECT_ROOT%\.venv\Scripts\python.exe"

if not exist "!PYTHON_EXE!" (
    echo [ERROR] Virtual environment not found at .venv.
    echo Please create it and install requirements.txt.
    pause
    exit /b 1
)

:: Build frontend if dist is missing
if not exist "%SCRIPT_DIR%..\frontend\dist\index.html" (
    echo [INFO] Building Astro frontend...
    cd /d "%SCRIPT_DIR%..\frontend"
    call npm run build
    cd /d "%SCRIPT_DIR%"
)

echo [INFO] Starting FastAPI server on http://127.0.0.1:8000 ...
echo [INFO] Press Ctrl+C in this window to stop the server.
echo.

:: Open default browser after 1.5 seconds
start "" powershell -Command "Start-Sleep -Milliseconds 1500; Start-Process 'http://127.0.0.1:8000'"

"!PYTHON_EXE!" "%SCRIPT_DIR%server.py"
pause

