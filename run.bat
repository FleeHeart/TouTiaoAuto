@echo off
chcp 65001 >nul
cd /d "%~dp0"
call venv\Scripts\activate.bat
echo 启动 TouTiaoAuto 可视化界面...
echo 打开后访问 http://127.0.0.1:8088
python nicegui_app.py
pause
