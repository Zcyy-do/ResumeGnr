# Resume Agent · 对话式简历生成

基于 FastAPI + LangGraph 的简历生成工具：录入真实资料、粘贴 JD、生成可溯源简历，并提供 ATS 评分、版本对比、投递追踪与本地草稿恢复。

## 快速启动

```bash
cd project
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

浏览器打开 `http://127.0.0.1:8000/`，健康检查为 `GET /api/health`。

## 配置

```bash
cp .env.example .env
```

- 不填 `MAAS_BASE_URL` / `MAAS_API_KEY` 时使用内置 Mock 模型，可离线演示。
- 填写 OpenAI 兼容 MaaS 配置后使用真实模型。
- 设置 `AUTH_TOKEN` 启用 API Key 鉴权；前端右上角「设置 API 密钥」输入。
- `DATA_KEY` 为 Fernet 密钥；留空时自动生成到 `data/.secret.key`。

## 测试与演示

```bash
python -m pytest
python -m app.demo
```

Git Bash 环境可运行 `bash scripts/ci.sh` 同时检查 Python 与前端 JS。

## 可选能力

- 扫描版 PDF OCR：安装 `pytesseract pdf2image`，并确保 `tesseract`、`pdftoppm` 在 PATH 中。
- PostgreSQL 迁移：安装 `psycopg[binary]`，设置 `DATABASE_URL`，运行 `python scripts/check_pg.py --migrate`。
- Docker：`docker compose up --build`。

完整说明见 `../readme/作品说明文档.md`。
