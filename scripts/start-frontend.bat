@echo off
REM ===========================================================================
REM  Cognitive Digital Twin — Frontend Starter (Windows)
REM
REM  Usage:
REM    double-click this file, OR
REM    open Command Prompt / PowerShell and run:  scripts\start-frontend.bat
REM
REM  The server listens on http://localhost:3000
REM  Prerequisites: Node.js 18+ (https://nodejs.org/)
REM ===========================================================================

setlocal

REM Switch to the project root (parent of this scripts\ folder)
cd /d "%~dp0\.."
set PROJECT_ROOT=%CD%
set FRONTEND_DIR=%PROJECT_ROOT%\frontend

echo.
echo [start-frontend] Project root: %PROJECT_ROOT%
echo [start-frontend] Frontend dir: %FRONTEND_DIR%
echo.

REM ---- Check Node.js is installed ----
where node >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Node.js is not installed or not on PATH.
    echo         Install Node.js 18+ LTS from https://nodejs.org/
    pause
    exit /b 1
)

REM ---- Check Node version ----
for /f "tokens=*" %%i in ('node --version') do set NODE_VERSION=%%i
echo [start-frontend] Node.js version: %NODE_VERSION%

REM ---- Prefer bun if available, else npm ----
where bun >nul 2>nul
if not errorlevel 1 (
    echo [start-frontend] Using bun
    set PKG_MANAGER=bun
) else (
    echo [start-frontend] Using npm
    set PKG_MANAGER=npm
)

REM ---- Install dependencies if node_modules is missing ----
if not exist "%FRONTEND_DIR%\node_modules" (
    echo [start-frontend] Installing dependencies (first run, may take a few minutes)...
    cd /d "%FRONTEND_DIR%"
    if "%PKG_MANAGER%"=="bun" (
        bun install
    ) else (
        npm install
    )
    cd /d "%PROJECT_ROOT%"
)

REM ---- Start the dev server ----
echo [start-frontend] Starting Next.js dev server on http://localhost:3000
echo [start-frontend] Press Ctrl+C to stop.
echo.

cd /d "%FRONTEND_DIR%"
if "%PKG_MANAGER%"=="bun" (
    bun run dev
) else (
    npm run dev
)

REM Keep window open if the server crashed
if errorlevel 1 (
    echo.
    echo [start-frontend] Server exited with error. Press any key to close.
    pause >nul
)

endlocal
