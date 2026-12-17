@echo off
rem 双击关闭：结束占用 8123 的进程
for /f "tokens=5" %%p in ('netstat -ano ^| findstr ":8123" ^| findstr "LISTENING"') do taskkill /PID %%p /F >nul 2>nul
netstat -ano | findstr ":8123" | findstr "LISTENING" >nul
if errorlevel 1 (echo closed) else (echo still-running)
ping -n 3 127.0.0.1 >nul
