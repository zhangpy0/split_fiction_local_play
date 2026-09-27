@echo off
setlocal
chcp 65001 >nul
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\start_live_test.ps1" %*
set "sfExit=%errorlevel%"
if not "%sfExit%"=="0" pause
exit /b %sfExit%
