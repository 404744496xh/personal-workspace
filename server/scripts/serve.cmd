@echo off
rem Standalone workspace server, restarted on every .py change.
rem Called by scheduled task PersonalWorkspace-Server at logon.
rem Must run from the server directory, otherwise .env is not picked up.
rem uvicorn --reload on Windows only logs "Reloading..." and keeps the old
rem worker, so watchfiles restarts the whole process instead.
setlocal
rem Keep Python logs in UTF-8; the console default is GBK on Chinese Windows.
set PYTHONUTF8=1
cd /d "%~dp0.."
if not exist logs mkdir logs
".venv\Scripts\watchfiles.exe" --filter python "./.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8765" app >> logs\server.log 2>&1
