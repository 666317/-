@echo off
chcp 65001 >nul
title 2026世界杯预测系统

echo ╔══════════════════════════════════════════╗
echo ║   2026美加墨世界杯 AI预测系统           ║
echo ║   正在启动...                            ║
echo ╚══════════════════════════════════════════╝
echo.

cd /d "%~dp0"

set MANAGED_PYTHON=C:\Users\a1917\.workbuddy\binaries\python\versions\3.13.12\python.exe

echo [1/3] 检查Python环境...
"%MANAGED_PYTHON%" --version
if %errorlevel% neq 0 (
    echo ⚠️ 未找到Python，请安装Python 3.10+
    pause
    exit /b 1
)

echo [2/3] 启动服务...
echo.
echo 🌍 系统启动中...
echo.
echo 📡 打开浏览器访问: http://localhost:7654
echo.
echo ⏎ 按 Ctrl+C 停止服务
echo.

cd backend
"%MANAGED_PYTHON%" main.py

pause
