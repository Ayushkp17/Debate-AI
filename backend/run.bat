@echo off
setlocal
cd /d "%~dp0\.."
if not exist ".venv\Scripts\python.exe" (
    echo Error: Virtual environment not found in .venv folder.
    echo Please ensure the .venv folder exists.
    pause
    exit /b 1
)
echo Starting Multi-Agent Debate System...
.venv\Scripts\python.exe backend\src\main.py
pause
