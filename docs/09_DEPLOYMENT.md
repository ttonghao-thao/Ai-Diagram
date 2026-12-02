# 部署与存量升级

## Docker Compose

```bash
git clone https://github.com/ttonghao-thao/Ai-Diagram.git
cd Ai-Diagram
cp deploy/env.example deploy/.env
docker compose --env-file deploy/.env -f deploy/compose.yaml up -d --build --wait
curl -fsS http://127.0.0.1:8000/health
```

打开 [工作台](http://127.0.0.1:8000/)。首次构建需要访问基础镜像、Debian 软件源、npm 和 Python 依赖源。官方 drawio-mcp 源码和 ELK 文件随仓库存放于 `deploy/vendor/`。安装脚本验证 SHA-256 和服务版本，再按官方锁文件安装依赖。FastAPI 自动启动两个官方 MCP 进程，运行期使用镜像内产物并关闭官方服务的网络 `fetch`。

| 用途 | 默认宿主路径 | 容器路径 |
|---|---|---|
| SQLite、版本和用户素材 | `/mnt/ai-diagram/data` | `/data/storage` |
| 服务与访问日志 | `/mnt/ai-diagram/logs` | `/data/logs` |
| 官方 Server 和布局资源 | 从仓库内的锁定归档安装 | `/opt/drawio-mcp` |

在 `deploy/.env` 中设置 `STUDIO_DATA_DIR`、`STUDIO_LOG_DIR` 或 `STUDIO_PORT` 覆盖默认值。宿主机路径使用 Docker 可写的绝对路径。`studio.log` 记录按请求关联的 MCP 调用，`access.log` 记录状态。文件达 10 MiB 后轮转，保留 3 份轮转文件。

## 模型与限额

| 变量 | 默认值和使用方法 |
|---|---|
| `LLM_ENABLED`、`LLM_PROVIDER` | `false`、`mock`。真实文本入口设置 `true`、`openai` |
| `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL` | 使用 OpenAI-compatible 端点时设置服务地址、凭据和模型名 |
| `LLM_TIMEOUT_SECONDS`、`LLM_MAX_RETRIES` | `60`、`2`。模型调用超时与修复次数 |
| `LLM_RESPONSE_FORMAT` | `json_object`。可配置 `json_schema`，提供供应商响应兼容处理 |
| `LLM_REASONING_EFFORT`、`LLM_PRIVATE_ENDPOINT` | 推理参数由端点能力决定，私有端点需要经确认。进程仅将必要语义传给模型 |
| `DRAWIO_MCP_TIMEOUT_SECONDS` | `30`。单次工具调用超时，支持自动重连 |
| `MAX_DRAWIO_UPLOAD_BYTES`、`MAX_XML_CELLS` | `10485760`、`5000`。文件与 cell 限额 |

Graph JSON 和源格式转换可以在 LLM 关闭时运行。模型凭据只注入环境。裸机前置、构建和启动见 [README](../README.md#裸机开发)。裸机 `DRAWIO_MCP_ROOT` 默认为仓库下的 `.drawio-mcp`。存储位置分别由 `STORAGE_ROOT` 和 `DATABASE_PATH` 控制。

## 存量升级

升级前停服并备份完整存储目录，包含 `studio.db`、图纸和全部历史快照。已有绑定挂载保持容器路径 `/data/storage`，更新镜像后复核历史下载 SHA-256、个人素材和偏好。SQLite 版本索引记录运行时绝对路径。

已使用绑定挂载的部署完成备份后，从仓库根目录执行下列命令，继续使用现有的 `deploy/.env`。

```bash
git pull --ff-only
docker compose --env-file deploy/.env -f deploy/compose.yaml up -d --build --wait
```

早期使用 `studio-data` 命名卷的部署，先识别并保留源卷。以下命令从仓库根目录运行，将源卷复制到当前 Compose 指定的空数据目录。

```bash
compose() { docker compose --env-file deploy/.env -f deploy/compose.yaml "$@"; }
container_id="$(compose ps -aq studio)"
old_volume="$(docker inspect --format '{{range .Mounts}}{{if and (eq .Type "volume") (eq .Destination "/data/storage")}}{{.Name}}{{end}}{{end}}' "$container_id")"
test -n "$old_volume" && docker volume inspect "$old_volume" >/dev/null && compose stop studio
compose build studio
compose run --rm --no-deps -v "$old_volume:/from:ro" --entrypoint sh studio -ec '
  test -z "$(ls -A /data/storage)" || { echo "请使用空的目标数据目录" >&2; exit 1; }
  test -f /from/studio.db
  cp -a /from/. /data/storage/
'
compose up -d --wait
```

旧容器已移除时，使用 `docker volume ls --filter label=com.docker.compose.volume=studio-data` 确认该部署的源卷。复制后检查所有历史版本和导出、素材与偏好，继续保留已验证的备份。

Compose 默认对宿主端口提供单实例工作台，运行在受控访问边界内。图纸和日志保存在部署方的宿主机。部署后的生成、回导、重启和 Windows 实机步骤见 [验证手册](10_VERIFICATION_MANUAL.md)。

## 官方构建资源

- `drawio-mcp.tar.gz` 由官方提交 `b7941af5541ba45edb72d6db164302294bf6cb40` 的 `LICENSE`、`mcp-tool-server`、`mcp-app-server`、`shared`、`shape-search` 经 `git archive --format=tar` 与 `gzip -n -9` 原样打包。两个服务随各自的官方 `package-lock.json` 安装。[官方固定源码](https://github.com/jgraph/drawio-mcp/tree/b7941af5541ba45edb72d6db164302294bf6cb40)
- `drawio-elk.min.js.gz` 来自官方 draw.io 提交 `7afea0175e310a1d0ac2dad8ccc3b4ada0b01b38` 的 `src/main/webapp/js/elk/drawio-elk.min.js`。解压后字节与 V2.0 原锁定的 ELK 相同，许可随镜像安装。[官方 ELK 文件](https://github.com/jgraph/drawio/blob/7afea0175e310a1d0ac2dad8ccc3b4ada0b01b38/src/main/webapp/js/elk/drawio-elk.min.js)
- 更新上游时同步更新归档、安装脚本中的版本与摘要，并核对后端 MCP 会话中的锁定提交和工具版本。完整构建后检查 `/health`、原生图纸生成和源格式转换。[安装脚本](../deploy/install-drawio-mcp.sh) · [会话版本检查](../backend/app/services/mcp.py)
