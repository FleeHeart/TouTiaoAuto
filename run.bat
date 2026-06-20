@echo off
chcp 65001 >nul
cd /d "%~dp0"
call venv\Scripts\activate.bat
echo Starting TouTiaoAuto...
echo Open http://127.0.0.1:8088 in your browser
python nicegui_app.py
pause
