@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ========================================
echo    TouTiaoAuto - 初始化安装
echo ========================================
echo.

echo [1/4] 创建虚拟环境...
python -m venv venv
if %errorlevel% neq 0 (
    echo 请先安装 Python 3.10+
    pause
    exit /b 1
)
echo  完成

echo [2/4] 安装依赖...
call venv\Scripts\pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo 安装失败，请检查网络
    pause
    exit /b 1
)
echo  完成

echo [3/4] 创建配置文件...
if not exist .env (
    copy .env.template .env
    echo  已创建 .env，请用 set_key.bat 配置 API Key 和飞书 Webhook
) else (
    echo  .env 已存在，跳过
)
echo  完成

echo [4/4] 创建 output 目录...
if not exist output mkdir output
echo  完成

echo.
echo ========================================
echo  安装完成！
echo.
echo  下一步：
echo   1. 双击 set_key.bat 配置 API Key
echo   2. 编辑 .env 填写 FEISHU_WEBHOOK
echo   3. 双击 run_interactive.bat 测试运行
echo   4. 右键管理员运行 scheduler_setup.ps1 注册定时任务
echo ========================================
pause
