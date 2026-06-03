@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ===== 傍晚商业版块 =====
call venv\Scripts\activate.bat
python run.py --evening
pause
