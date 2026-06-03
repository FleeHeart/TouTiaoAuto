@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ===== 早间科技版块 =====
call venv\Scripts\activate.bat
python run.py --morning
pause
