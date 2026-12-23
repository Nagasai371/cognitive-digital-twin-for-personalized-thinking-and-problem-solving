@echo off
REM ===========================================================================
REM  Cognitive Digital Twin — Backend Starter (Windows)
REM
REM  Usage:
REM    double-click this file, OR
REM    open Command Prompt / PowerShell and run:  scripts\start-backend.bat
REM
REM  The server listens on 0.0.0.0:8000.
REM  Logs are written to backend\backend.log
REM ===========================================================================

setlocal

REM Switch to the project root (parent of this scripts\ folder)
cd /d "%~dp0\.."
set PROJECT_ROOT=%CD%
set BACKEND_DIR=%PROJECT_ROOT%\backend

echo.
echo [start-backend] Project root: %PROJECT_ROOT%
echo [start-backend] Backend dir:  %BACKEND_DIR%
echo.

REM ---- Check Python is installed ----
where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python is not installed or not on PATH.
    echo         Install Python 3.10+ from https://www.python.org/downloads/windows/
    echo         Make sure to check "Add Python to PATH" during installation.
    pause
    exit /b 1
)

REM ---- Activate venv if it exists, else create it ----
if exist "%BACKEND_DIR%\venv\Scripts\activate.bat" (
    echo [start-backend] Activating virtual environment...
    call "%BACKEND_DIR%\venv\Scripts\activate.bat"
) else (
    echo [start-backend] Creating virtual environment...
    cd /d "%BACKEND_DIR%"
    python -m venv venv
    call "venv\Scripts\activate.bat"
    echo [start-backend] Installing dependencies (this may take a few minutes)...
    pip install --upgrade pip
    pip install -r requirements.txt
    cd /d "%PROJECT_ROOT%"
)

REM ---- Check dependencies are installed ----
python -c "import fastapi, sqlalchemy, bcrypt" >nul 2>nul
if errorlevel 1 (
    echo [start-backend] Dependencies missing, installing...
    cd /d "%BACKEND_DIR%"
    pip install -r requirements.txt
    cd /d "%PROJECT_ROOT%"
)

REM ---- Start the server ----
echo [start-backend] Starting FastAPI backend on http://localhost:8000
echo [start-backend] API docs: http://localhost:8000/docs
echo [start-backend] Press Ctrl+C to stop.
echo.

cd /d "%BACKEND_DIR%"
python run.py

REM Keep window open if the server crashed
if errorlevel 1 (
    echo.
    echo [start-backend] Server exited with error. Press any key to close.
    pause >nul
)

endlocal
