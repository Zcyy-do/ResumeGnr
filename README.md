# Resume Agent

对话式简历生成与投递追踪工具。录入真实资料、粘贴目标岗位 JD，生成可溯源简历，并提供 ATS 评分、关键词采纳、版本对比、PDF/DOCX 导出与投递状态看板。

## 快速启动

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

打开 `http://127.0.0.1:8000/`，健康检查为 `GET /api/health`。

不配置 MaaS 时自动使用 Mock 模型，可离线演示；配置 `.env` 中的 `MAAS_BASE_URL` / `MAAS_API_KEY` 后使用真实模型。设置 `AUTH_TOKEN` 可启用 API Key 鉴权。

## 主要功能

- 自然语言解析、表单编辑、JSON 高级编辑三种资料录入方式
- JD 关键词提取、缺失关键词一键采纳、ATS 评分与溯源校验
- 三套简历模板，HTML / PDF / DOCX 多格式导出
- 历史版本可视化对比、投递看板拖拽管理
- 浏览器本地草稿自动保存，刷新后恢复
- 可选扫描 PDF OCR、PostgreSQL 迁移、Docker 部署

## 验证

```bash
python -m pytest
python -m app.demo
```

当前测试：**45 passed**。
