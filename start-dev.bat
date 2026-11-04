@echo off
REM KnowledgeMate local dev launcher (Windows).
REM Starts 4 processes: API, Celery worker, outbox dispatcher, Vite dev server.
REM Without the worker and the outbox dispatcher, uploads stay "pending" forever.

setlocal
cd /d "%~dp0"

set "PY=%USERPROFILE%\.conda\envs\knowledgemate\python.exe"
if not exist "%PY%" set "PY=python"

set "CELERY=%USERPROFILE%\.conda\envs\knowledgemate\Scripts\celery.exe"
if not exist "%CELERY%" set "CELERY=celery"

echo Python : %PY%
echo Celery : %CELERY%
echo.

start "KM-API" cmd /k ""%PY%" -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"
start "KM-Worker" cmd /k ""%CELERY%" -A app.tasks.celery_app.celery_app worker --pool=solo -l info"
start "KM-Outbox" cmd /k ""%PY%" -m app.tasks.outbox_dispatcher"
start "KM-Web" cmd /k "cd /d %~dp0frontend && npm run dev"

echo Four windows launched: API(8000), Worker, Outbox, Web(5173).
endlocal
