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

## 使用流程

1. 点击「加载示例资料」快速体验，或在「录入我的真实资料」中粘贴自然语言、上传旧简历，然后点击「智能解析资料」。
2. 解析结果会先显示摘要；确认无误后点击「确认使用」。若未识别到教育、技能或项目，会给出提示。
3. 也可以通过「编辑结构化资料」在表单或 JSON 中修改。表单编辑内容会自动保存到本地草稿，未点击「应用表单」也不会丢失。
4. 粘贴目标岗位 JD，选择模板，点击「生成我的简历」。
5. 查看 ATS 评分，点击「评分明细」可展开评分公式、覆盖率、量化占比、结构完整度和溯源结果。缺失关键词可一键采纳，并可立即重新生成。
6. 下载 HTML / PDF / DOCX；在「历史版本」中对比，在「投递追踪」中拖拽更新状态。
7. 刷新后草稿自动恢复；不需要时点击「清除草稿」重置。

## 主要功能

- 自然语言解析、表单编辑、JSON 高级编辑三种资料录入方式
- 解析结果二次确认与缺失字段提示
- JD 关键词提取、缺失关键词一键采纳、ATS 评分与溯源校验
- 可展开的评分明细，展示评分构成与问题项
- 三套简历模板，HTML / PDF / DOCX 多格式导出
- 历史版本可视化对比、投递看板拖拽管理
- 浏览器本地草稿自动保存（含未应用的表单编辑），支持一键清除
- 可选扫描 PDF OCR、PostgreSQL 迁移、Docker 部署

## 验证

```bash
python -m pytest
python -m app.demo
```

当前测试：**46 passed**。
