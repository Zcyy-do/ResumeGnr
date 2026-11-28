#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../project" && pwd)"
cd "$ROOT"

python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt

if [ ! -f .env ]; then
  cp .env.example .env
fi

echo "安装完成。启动命令："
echo "  cd project && source .venv/bin/activate && python -m uvicorn app.main:app --host 127.0.0.1 --port 8000"

# 可选能力，按需取消注释：
# pip install pytesseract pdf2image
# pip install 'psycopg[binary]'
