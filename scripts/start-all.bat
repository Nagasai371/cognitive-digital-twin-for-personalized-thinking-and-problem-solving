@echo off
REM ===========================================================================
REM  Cognitive Digital Twin — Full Stack Starter (Windows)
REM
REM  Starts BOTH the backend (port 8000) and frontend (port 3000) in
REM  separate windows. Close those windows to stop the servers.
REM
REM  Usage: double-click this file
REM ===========================================================================

setlocal
cd /d "%~dp0"

echo.
echo [start-all] Launching backend and frontend in separate windows...
echo [start-all] Backend window:  http://localhost:8000 (API docs: /docs)
echo [start-all] Frontend window: http://localhost:3000
echo [start-all] Close those windows to stop the servers.
echo.

REM Launch backend in a new window
start "Cognitive Digital Twin — Backend" cmd /k "%~dp0start-backend.bat"

REM Wait a few seconds for backend to boot before frontend
timeout /t 5 /nobreak >nul

REM Launch frontend in a new window
start "Cognitive Digital Twin — Frontend" cmd /k "%~dp0start-frontend.bat"

echo [start-all] Both servers launched. You can close this window.
timeout /t 3 /nobreak >nul

endlocal
