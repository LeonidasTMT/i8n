@echo off
REM Translation Harness launcher (detached-safe, generic).
REM Usage: run_server.bat [port]
REM Logs go to logs\server.log (gitignored). Config: harness.config.json (optional).
setlocal
set PORT=%1
if "%PORT%"=="" set PORT=8377
cd /d "%~dp0"
if not exist logs mkdir logs
python -X utf8 app\server.py --port %PORT% >> logs\server.log 2>&1