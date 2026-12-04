@echo off
title ExamSnap Launcher
cd /d C:\Users\ganes\exam_resizer

echo ==================================================
echo        Starting ExamSnap Full Suite
echo ==================================================

REM Find PC Local IPv4 address for mobile access
set "PC_IP="
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /i "IPv4"') do (
    for /f "tokens=1" %%b in ("%%a") do (
        if not defined PC_IP set "PC_IP=%%b"
    )
)
if not defined PC_IP set "PC_IP=127.0.0.1"

echo PC Local IP : %PC_IP%
echo PC App URL  : http://localhost:3000/frontend_web/index.html
echo Phone URL   : http://%PC_IP%:3000/frontend_web/index.html
echo API Docs    : http://127.0.0.1:8000/docs
echo ==================================================

REM Close any previous ExamSnap windows if running
taskkill /F /IM cmd.exe /FI "WINDOWTITLE eq ExamSnap Backend*" >nul 2>&1
taskkill /F /IM cmd.exe /FI "WINDOWTITLE eq ExamSnap Web UI*" >nul 2>&1

REM Start FastAPI Backend on port 8000 (0.0.0.0 allows mobile access)
start "ExamSnap Backend" cmd /k "cd /d C:\Users\ganes\exam_resizer && python -m uvicorn backend:app --host 0.0.0.0 --port 8000 --reload"

REM Wait 2 seconds and start Frontend HTTP Server on port 3000
timeout /t 2 >nul
start "ExamSnap Web UI" cmd /k "cd /d C:\Users\ganes\exam_resizer && python -m http.server 3000 --bind 0.0.0.0"

REM Wait 2 seconds and open app in default browser
timeout /t 2 >nul
start "" "http://localhost:3000/frontend_web/index.html"

echo ExamSnap services started! Keep Backend and Web UI windows open while using.
pause