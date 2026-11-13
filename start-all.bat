@echo off
title FixFlow Services Launcher
echo ========================================================
echo           FixFlow 2.0 Local Services Launcher
echo ========================================================
echo.

echo 1. Checking Docker PostgreSQL container...
"C:\Program Files\Docker\Docker\resources\bin\docker-compose.exe" up -d db

echo.
echo 2. Starting FastAPI Backend (Port 8000)...
start "FixFlow Backend [Port 8000]" cmd /k "cd /d %~dp0adahan-mamasharipov\backend && set UV_PYTHON_INSTALL_DIR=%~dp0.uv-python&& set UV_CACHE_DIR=%~dp0.uv-cache&& %USERPROFILE%\.local\bin\uv.exe run uvicorn app.main:app --host 0.0.0.0 --port 8000"

echo.
echo 3. Starting Next.js Web Frontend (Port 3000)...
start "FixFlow Web Frontend [Port 3000]" cmd /k "cd /d %~dp0adahan-mamasharipov\web && %USERPROFILE%\.bun\bin\bun.exe run dev"

echo.
echo ========================================================
echo All services launched in separate windows!
echo - API Docs:     http://localhost:8000/docs
echo - Web Frontend: http://localhost:3000
echo ========================================================
pause

