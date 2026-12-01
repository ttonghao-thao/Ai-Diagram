# Ai-Diagram Studio

从文字或 Graph JSON 生成可编辑的 `.drawio` 图纸。在 Windows draw.io Desktop 精修后可回导，保留历史版本，并预览、确认 AI 增量修改。当前正式图类为网络拓扑和业务架构。工作台提供图纸管理、素材、主题和质量检查。

## 本地启动

在仓库根目录执行。使用 Node.js 20+ 和 Python 3.11 或 3.12（已验证版本）。默认关闭 LLM，Graph JSON 生成可直接使用。

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix renderer ci
npm --prefix renderer run build
npm --prefix frontend ci
npm --prefix frontend run build
.venv/bin/python -m uvicorn app.main:app --app-dir backend
```

打开 [工作台](http://127.0.0.1:8000/)。可以加载网络、业务和三机房组网模板，生成独立图纸。在草稿中可为单台或同类型设备选图标。[三机房 Graph](fixtures/templates/multi_site_network.graph.json) · [三机房图纸](out/multi_site_network.drawio)

## 文档入口

- 开发前按任务查对应章节。[AGENTS](AGENTS.md) · [项目上下文](PROJECT_CONTEXT.md)
- 查看当前能力、验收状态和已知差距。[当前状态](CURRENT_STATUS.md) · [本次实施与治理报告](IMPLEMENTATION_REPORT.md)
- 查看容器、模型配置、备份、命名卷迁移和实机步骤。[部署](docs/09_DEPLOYMENT.md) · [验证手册](docs/10_VERIFICATION_MANUAL.md)
