@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

set "GIT="
if exist "%ProgramFiles%\Git\cmd\git.exe" set "GIT=%ProgramFiles%\Git\cmd\git.exe"
if defined GIT goto have_git
if exist "%ProgramFiles(x86)%\Git\cmd\git.exe" set "GIT=%ProgramFiles(x86)%\Git\cmd\git.exe"
if defined GIT goto have_git
if exist "%LOCALAPPDATA%\Programs\Git\cmd\git.exe" set "GIT=%LOCALAPPDATA%\Programs\Git\cmd\git.exe"
if defined GIT goto have_git
where git >nul 2>nul
if not errorlevel 1 set "GIT=git"
if defined GIT goto have_git
echo 找不到 Git，请先安装 Git for Windows：https://git-scm.com/download/win
pause
exit /b 1
:have_git

if not exist ".git" (
  echo 当前目录不是 Git 仓库：%cd%
  pause
  exit /b 1
)

echo 正在检查改动...
"%GIT%" add -A
"%GIT%" diff --cached --quiet
if errorlevel 1 goto do_commit
echo 没有新的文件改动，直接检查推送。
goto do_push

:do_commit
"%GIT%" commit -m "Auto update: %date% %time%"
if errorlevel 1 goto commit_failed

:do_push
echo 正在推送到 GitHub...
"%GIT%" push -u origin main
if errorlevel 1 goto push_failed

echo.
echo 上传成功。
pause
exit /b 0

:commit_failed
echo.
echo 提交失败，请把上面的错误发给大肥鱼。
pause
exit /b 1

:push_failed
echo.
echo 推送失败：第一次使用请在弹出窗口登录 GitHub；如果已登录仍失败，把上面的错误发给大肥鱼。
pause
exit /b 1
