# 09｜部署方案

服务端运行在 Linux 或 macOS。推荐 Linux。用户在 Windows 运行 draw.io Desktop。

## 1. Docker Compose

```bash
git clone https://github.com/ttonghao-thao/Ai-Diagram.git && cd Ai-Diagram/deploy
cp env.example .env          # 默认关闭 LLM，可直接从 Graph JSON 生成
docker compose up -d --build
```

单容器封装 backend、renderer 和 frontend 静态产物。镜像内通过 `npm ci` 安装锁定的依赖并预构建。`docker compose ps` 显示 `healthy` 后，访问 `http://127.0.0.1:8000/health`，预期返回 `{"status":"ok","rendererAvailable":true}`。

| 用途 | 默认宿主机目录 | 容器目录 |
|---|---|---|
| SQLite 和图纸版本快照 | `/mnt/ai-diagram/data` | `/data/storage` |
| 服务日志 `studio.log`、访问日志 `access.log` | `/mnt/ai-diagram/logs` | `/data/logs` |

Compose 会创建缺失的宿主机目录。在 `deploy/.env` 中可用 `STUDIO_DATA_DIR` 和 `STUDIO_LOG_DIR` 覆盖路径，填写 Docker 可写的绝对路径。从仓库根目录执行时，在 `docker compose` 的子命令前加 `--env-file deploy/.env -f deploy/compose.yaml`。日志仍可通过 `docker compose logs studio` 查看。每个日志文件达到 10 MiB 时轮转，保留 3 个轮转文件。访问日志仅记录时间、日志级别和 HTTP 状态。

### 从 `studio-data` 命名卷升级

如果已有部署使用命名卷，从更新后的 `deploy/` 执行以下命令，再启动新版。已有数据需要停服后复制到新 Compose 配置指向的空目录，SQLite 和版本文件一并迁移。

```bash
container_id="$(docker compose ps -aq studio)"
old_volume="$(docker inspect --format '{{range .Mounts}}{{if and (eq .Type "volume") (eq .Destination "/data/storage")}}{{.Name}}{{end}}{{end}}' "$container_id")"
test -n "$old_volume" && docker volume inspect "$old_volume" >/dev/null &&
  docker compose stop studio &&
  docker compose run --rm --no-deps -v "$old_volume:/from:ro" --entrypoint sh studio -ec '
    existing="$(ls -A /data/storage)"
    if [ -n "$existing" ]; then
      echo "目标数据目录已有内容，已停止复制" >&2
      exit 1
    fi
    cp -a /from/. /data/storage/
  '
```

如果旧容器已移除，使用 `docker volume ls --filter label=com.docker.compose.volume=studio-data` 找到属于该部署的卷，将卷名称赋给 `old_volume` 后从 `test -n` 行继续。

复制成功后执行 `docker compose up -d --build`。核对既有图纸及版本能读取和下载，保留旧卷作为回滚备份。复制失败时先核对源卷和目标目录，重试时使用空目标目录。

## 2. 裸机部署

前置为 Node.js 20+ 和 Python 3.11 或 3.12。以下用 3.12 建立虚拟环境。

```bash
git clone https://github.com/ttonghao-thao/Ai-Diagram.git && cd Ai-Diagram
python3.12 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
npm --prefix renderer ci
npm --prefix renderer run build
npm --prefix frontend ci
npm --prefix frontend run build
LLM_ENABLED=false .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --app-dir backend
```

服务进程可由 systemd 托管。预览令牌存在单个进程，在实机使用单 worker。按访问需求配置受控内网或外部接入层，见 [部署限制](#6-已知部署限制)。

## 3. 环境变量

| 变量 | 默认 | 说明 |
|---|---|---|
| `LLM_ENABLED` / `LLM_PROVIDER` | false / mock | 支持 mock 和 openai。关闭时可从 Graph JSON 生成 |
| `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` | 空 | 选择 `openai` 时设置兼容服务地址、凭据和模型。凭据通过部署环境注入 |
| `LLM_TIMEOUT_SECONDS` / `LLM_MAX_RETRIES` | 60 / 2 | 模型调用超时与修复轮数 |
| `LLM_RESPONSE_FORMAT` | `json_object` | `json_schema` 向供应商传契约，拒绝或无有效内容时尝试兼容响应 |
| `LLM_REASONING_EFFORT` / `LLM_PRIVATE_ENDPOINT` | 空 / false | 前者按供应商能力设置。后者只用于经确认的私有端点 |
| `SHAPE_SEARCH_ENGINE` | `legacy` | 设为 `official` 启用固定版本的离线素材排序 |
| `ROUTING_ENGINE` | `legacy` | `libavoid` 对可重算的正交路径评估候选，`auto` 只评估现有路径碰撞的边 |
| `RENDERER_CLI` | `renderer/dist/src/cli.js` | 渲染器 CLI 位置 |
| `RENDERER_TIMEOUT_SECONDS` / `RENDERER_OUTPUT_LIMIT_BYTES` | 60 / 8MB | 子进程超时与输出上限 |
| `ICONS_DIR` | `renderer/assets/icons` | 自定义 SVG 图标目录 |
| `STORAGE_ROOT` / `DATABASE_PATH` | 仓库下 `storage/` / `storage/studio.db` | 版本根和 SQLite 文件。覆盖路径时分别设置，容器默认见挂载表 |
| `STUDIO_DATA_DIR` | `/mnt/ai-diagram/data` | Compose 数据绑定挂载源路径 |
| `STUDIO_LOG_DIR` | `/mnt/ai-diagram/logs` | Compose 日志绑定挂载源路径 |
| `MAX_DRAWIO_UPLOAD_BYTES` / `MAX_XML_CELLS` | 10MB / 5000 | 上传安全上限 |
| `FRONTEND_DIST` | `frontend/dist` | 静态工作台目录 |

路径变量覆盖时填写运行环境中的绝对路径。容器部署通常保留镜像默认路径，仅在 `deploy/.env` 调整宿主机绑定和模型等必要配置。覆盖导致过往故障的经过见 [L-03](../LESSONS_LEARNED.md)。

## 4. 数据、备份与升级

- 停服后备份整个数据目录。Compose 使用宿主机 `STUDIO_DATA_DIR`，裸机使用 `STORAGE_ROOT`。备份包含 `studio.db` 和 `diagrams/<id>/vNNNN/` 图纸快照。
- 升级前停服备份，从干净检出的目录构建镜像以避免把宿主机运行快照装入构建上下文。重建启动后抽查各历史版本的下载摘要。
- 回滚部署时恢复对应代码和数据目录备份。SQLite 保存版本文件的运行时绝对路径，挂载变更后应保留容器内路径。裸机迁移到新路径需要单独验证旧版下载。

## 5. 部署后验证

1. `curl -fsS http://127.0.0.1:8000/health`，检查 `rendererAvailable` 为 `true`
2. 工作台“生成图纸”加载示例 → 创建 → 下载 `.drawio`
3. 在宿主机数据目录检查 `studio.db` 和 `diagrams/` 版本快照，在日志目录检查 `studio.log` 和 `access.log`。
4. （Windows）draw.io Desktop 打开下载文件，编辑保存后走“导入回导”页
5. 完整验收步骤见 [验证手册](10_VERIFICATION_MANUAL.md)。

## 6. 已知部署限制

- Compose 默认映射宿主机的 `8000`，应用没有身份鉴权。部署在受控访问边界内，并核对宿主防火墙。
- 容器和目标服务器的当前证据、单进程状态和健康检查局限集中维护在 [当前状态](../CURRENT_STATUS.md#风险与建议)。
