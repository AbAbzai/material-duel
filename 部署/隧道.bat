@echo off
chcp 65001 >nul
cd /d %~dp0..
if not exist logs mkdir logs
echo [%date% %time%] starting cloudflared >> logs\cloudflared.log
cloudflared tunnel run material-duel >> logs\cloudflared.log 2>&1
