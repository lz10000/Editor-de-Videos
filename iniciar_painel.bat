@echo off
cd /d "%~dp0"
echo Iniciando Editor de Videos Studio em http://127.0.0.1:8000 ...
start "" http://127.0.0.1:8000
.\.venv\Scripts\python -m uvicorn app.server:app --host 127.0.0.1 --port 8000
pause
