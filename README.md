# Ai-Diagram Studio

从自然语言或已确认的 Graph JSON 生成可编辑的 `.drawio` 图纸。工作台支持拓扑复核、素材替换、质量检查、版本管理和 Desktop 回导。官方 drawio-mcp Tool Server 和 App Server 负责绘图。

## Docker Compose

```bash
git clone https://github.com/ttonghao-thao/Ai-Diagram.git
cd Ai-Diagram
cp deploy/env.example deploy/.env
docker compose --env-file deploy/.env -f deploy/compose.yaml up -d --build --wait
curl -fsS http://127.0.0.1:8000/health
```

打开工作台，从“生成图纸”加载网络、业务或三机房精确布局样例。自然语言输入先配置 OpenAI-compatible 模型。出现关系确认或视觉提示时，可以核对草稿或下载候选图，再确认保存。“源格式转换”提供流程图、泳道图、ER、时序图和 CSV 文件。已有部署保留 `deploy/.env` 并按部署手册升级。[工作台](http://127.0.0.1:8000/) · [模型与部署](docs/09_DEPLOYMENT.md)

## 裸机开发

在仓库根目录执行。使用 Node.js 22、Python 3.11 或 3.12、tar、gzip 和 OpenSSL。

```bash
sh deploy/install-drawio-mcp.sh "$PWD/.drawio-mcp"
python3.12 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
.venv/bin/python -m uvicorn app.main:app --app-dir backend
```

FastAPI 自动启动并管理两个官方服务。两个服务通过真实工具探测后，`/health` 返回 HTTP 200。[架构](ARCHITECTURE.md) · [当前状态](CURRENT_STATUS.md) · [验证手册](docs/10_VERIFICATION_MANUAL.md) · [实施与证据](IMPLEMENTATION_REPORT.md)
