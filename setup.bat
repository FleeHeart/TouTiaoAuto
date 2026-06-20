@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo ========================================
echo    TouTiaoAuto - Initial Setup
echo ========================================
echo.
echo [1/4] Creating virtual environment...
python -m venv venv
if %errorlevel% neq 0 (
    echo Please install Python 3.10+ first
    pause
    exit /b 1
)
echo  Done
echo [2/4] Installing dependencies...
call venv\Scripts\pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo Install failed, check network
    pause
    exit /b 1
)
echo  Done
echo [3/4] Creating config file...
if not exist .env (
    copy .env.template .env
    echo  Created .env - use set_key.bat to configure API Key
) else (
    echo  .env exists, skipping
)
echo  Done
echo [4/4] Creating output directory...
if not exist output mkdir output
echo  Done
echo.
echo ========================================
echo  Setup complete!
echo.
echo  Next steps:
echo   1. Run set_key.bat to configure API Key
echo   2. Edit .env to set FEISHU_WEBHOOK
echo   3. Double-click run.bat to start
echo ========================================
pause
