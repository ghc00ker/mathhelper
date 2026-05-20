@echo off
chcp 65001 >nul
setlocal

cd /d "%~dp0backend"

if not exist ".venv\" (
    echo [1/3] 创建虚拟环境...
    python -m venv .venv
)

call .venv\Scripts\activate.bat

echo [2/4] 安装依赖...
pip install -q -r requirements.txt

if not exist ".env" (
    echo.
    echo ⚠ 未发现 .env, 已从 .env.example 复制一份, 请填入 API Key 后重新运行此脚本
    copy /Y .env.example .env >nul
    notepad .env
    exit /b 1
)

echo [3/4] 准备前端本地依赖 (MathLive/KaTeX/marked/Tailwind)...
python setup_vendor.py

echo [4/4] 启动服务 http://localhost:8000 ...
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
