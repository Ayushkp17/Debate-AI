@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Error: Virtual environment not found in .venv folder.
    echo Please ensure the .venv folder exists and dependencies are installed.
    pause
    exit /b 1
)

echo Starting Multi-Agent Debate Web Interface...
.venv\Scripts\python.exe -m uvicorn backend.src.app:app --host 127.0.0.1 --port 8000 --reload

pause
