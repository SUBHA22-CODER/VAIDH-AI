@echo off
rem Installs VAIDH the first time, then starts it. Double-click this file.
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1

if exist ".venv\Scripts\python.exe" goto installed
echo Creating the Python environment...
py -3 -m venv .venv 2>nul || python -m venv .venv
if not exist ".venv\Scripts\python.exe" (
  echo Python was not found. Install Python 3.13 from https://www.python.org/downloads/
  echo Tick "Add python.exe to PATH" in the installer, then run this file again.
  pause
  exit /b 1
)

:installed
if exist ".venv\vaidh_ready.txt" goto ready
echo Installing VAIDH. This needs the internet and can take a few minutes...
".venv\Scripts\python.exe" -m pip install -e ".[dev]" || goto failed
".venv\Scripts\vaidh.exe" ingest || goto failed
echo ready> ".venv\vaidh_ready.txt"

:ready
if not exist ".env" copy ".env.example" ".env" >nul

rem A hosted model such as Gemini, set in .env, needs no local model server.
findstr /i /b /c:"VAIDH_REASONING_BASE_URL=https:" ".env" >nul && goto start

rem 11434 is Ollama, 8081 is llama.cpp. With neither, use the offline rules.
curl -s -o nul --max-time 3 http://127.0.0.1:11434/ && goto start
curl -s -o nul --max-time 3 http://127.0.0.1:8081/health && goto start
echo.
echo No model server is running. VAIDH will answer with simple offline rules.
set VAIDH_LLM_PROVIDER=mock

:start
echo.
echo VAIDH opens at http://127.0.0.1:8000
echo Keep this window open. Press Ctrl+C to stop.
start "" /b cmd /c "timeout /t 5 /nobreak >nul & start http://127.0.0.1:8000"
".venv\Scripts\vaidh.exe" serve
pause
exit /b 0

:failed
echo.
echo The installation did not finish. Copy the message above.
pause
exit /b 1
