@echo off
cd /d C:\Users\Admin\Desktop\Codex
start "" http://127.0.0.1:5050
.\.venv\Scripts\python.exe -m waitress --listen=127.0.0.1:5050 webapp:app
pause
