@echo off
cd /d C:\Users\Admin\Desktop\Codex
.\.venv\Scripts\python.exe -m ruff check webapp.py src tests
if errorlevel 1 exit /b 1
.\.venv\Scripts\python.exe -m black --check webapp.py src tests
if errorlevel 1 exit /b 1
.\.venv\Scripts\python.exe -m pytest
