@echo off
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo Python is not installed. See README-WINDOWS.md, step 1.
  pause
  exit /b 1
)
if not exist .venv (
  echo First start: setting up, this takes 1-2 minutes...
  python -m venv .venv
  .venv\Scripts\python -m pip install -r requirements.txt
)
echo Starting. Your browser will open. Close this window to stop.
start "" http://localhost:8000/sandbox
.venv\Scripts\python -m uvicorn app.main:app --port 8000
pause
