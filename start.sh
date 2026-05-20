#!/usr/bin/env bash
set -e
cd "$(dirname "$0")/backend"

if [ ! -d ".venv" ]; then
  echo "[1/3] 创建虚拟环境..."
  python3 -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate

echo "[2/4] 安装依赖..."
pip install -q -r requirements.txt

if [ ! -f ".env" ]; then
  echo
  echo "⚠ 未发现 .env, 已从 .env.example 复制一份, 请编辑后重新运行"
  cp .env.example .env
  exit 1
fi

echo "[3/4] 准备前端本地依赖 (MathLive/KaTeX/marked/Tailwind)..."
python setup_vendor.py

echo "[4/4] 启动服务 http://localhost:8000 ..."
exec python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
