@echo off
chcp 65001 >nul
cd /d %~dp0..
if not exist logs mkdir logs
set DD_TRUST_PROXY=cloudflare
echo [%date% %time%] starting server >> logs\server.log
C:\Users\czz20\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe web\server.py --host 127.0.0.1 --port 8123 >> logs\server.log 2>&1
