@echo off
setlocal
cd /d "%~dp0"
title NodeForge — Universal Config Studio
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 app.py
) else (
  python app.py
)
if errorlevel 1 (
  echo.
  echo NodeForge could not start. Check Python 3.10+ and try again.
  pause
)
endlocal
