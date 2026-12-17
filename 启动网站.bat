@echo off
rem 双击启动：后台起服务（隐藏窗口），然后打开网页
cd /d "%~dp0"
set "PY=C:\Users\czz20\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
if not exist "%PY%" set "PY=python"
netstat -ano | findstr ":8123" | findstr "LISTENING" >nul
if not errorlevel 1 (
  start "" "http://127.0.0.1:8123/web/"
  exit /b 0
)
powershell -NoProfile -WindowStyle Hidden -Command "Start-Process -FilePath '%PY%' -ArgumentList 'web\server.py','--port','8123' -WorkingDirectory '%~dp0' -WindowStyle Hidden"
ping -n 4 127.0.0.1 >nul
start "" "http://127.0.0.1:8123/web/"
