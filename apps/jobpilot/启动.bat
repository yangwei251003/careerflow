@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
echo Open http://127.0.0.1:8765 after startup. Press Ctrl+C to stop.
"%PY%" -m uvicorn app:app --host 127.0.0.1 --port 8765
pause
