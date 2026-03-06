@echo off
cd /d C:\Users\Admin\Desktop\Codex
call .venv\Scripts\activate.bat
start "" http://127.0.0.1:5000
python webapp.py
pause
