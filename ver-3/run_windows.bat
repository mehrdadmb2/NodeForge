@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

echo ================================================
echo   V2Ray / Xray Config Renamer Pro v5.1.0
echo ================================================
echo.

where py >nul 2>nul
if not errorlevel 1 (
    py -3 app.py
) else (
    python app.py
)

if errorlevel 1 (
    echo.
    echo The app did not start successfully.
    echo Check that Python 3.10 or newer is installed and added to PATH.
    echo See README_FA.md for help.
    pause
)
endlocal
