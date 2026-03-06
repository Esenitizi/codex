@echo off
cd /d C:\Users\Admin\Desktop\Codex
if not exist .venv (
  "C:\Program Files\Python312\python.exe" -m venv .venv
)
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
echo.
echo Environment ready.
pause
