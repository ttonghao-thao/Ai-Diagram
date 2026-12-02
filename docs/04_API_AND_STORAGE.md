# REST API 与版本存储

运行中的 `/api/docs` 和 `/api/openapi.json` 给出接口定义。业务成功响应包含 `requestId` 与 `data`。域错误包含 `error.code`、`message`、可选 `details`。文件下载携带 SHA-256 或标准附件信息。

| 分组 | 路径（前缀 `/api/v1`） | 实现 |
|---|---|---|
| 图纸及草稿 | `POST /diagrams/parse`、`GET/POST /diagrams`、`GET /diagrams/{id}`、`POST /diagrams/{id}/validate`、`POST /diagrams/create/{preview|confirm}` | [图纸路由](../backend/app/api/diagrams.py) |
| 布局与历史 | `POST /diagrams/{id}/layout`、`POST /diagrams/{id}/quality`、`GET /diagrams/{id}/versions`、`POST /diagrams/{id}/rollback` | [图纸路由](../backend/app/api/diagrams.py) |
| 原生文件 | `GET /diagrams/{id}/export/drawio?version=N`、`POST /diagrams/{id}/import/preview`、`POST /diagrams/{id}/import/commit` | [回导路由](../backend/app/api/imports.py) |
| 增量 | `POST /diagrams/{id}/patch/preview`、`POST /diagrams/{id}/patch/apply` | [Patch 路由](../backend/app/api/patches.py) |
| 源格式 | `GET /drawio/reference/{xml|mermaid}`、`POST /drawio/convert` | [格式路由](../backend/app/api/native.py) |
| 素材 | `/shapes/*`、`/themes`、`/preferences/shapes` | [素材路由](../backend/app/api/materials.py) |

`/health` 和 `/api/v1/health` 都以两项 MCP 会话就绪为条件返回 HTTP 200。原字段 `rendererAvailable` 表示官方绘图可用性，`drawioMcp` 提供 Tool 与 App 分项状态。HTTP 503 沿用 `RENDERER_UNAVAILABLE`，HTTP 502 沿用 `RENDERER_FAILED`，工具超时返回 `DRAWIO_MCP_TIMEOUT` 和 HTTP 504。

## 生成与候选确认

- `POST /diagrams/parse` 返回 `status`、`sourceReview`、`layoutPlan` 和可得的 `tokenUsage`。Graph 草稿存在待确认警告时，`POST /diagrams` 要求用户先核对并提交修订 Graph，或显式使用 `confirmDraft=true`。
- 明确指定图标未解析时返回 HTTP 422 和 `SHAPE_CONFIRMATION_REQUIRED`，附关联节点及可用的官方候选。布局冲突返回 HTTP 409 和约束对象。图纸结构与端点核对失败时不发布版本。
- 设备、节点标签重叠、线路穿越或分组溢出触发 `VISUAL_CONFIRMATION_REQUIRED`，返回 `diagramId`、`confirmationToken` 和候选质量。使用这两个字段调用 `/diagrams/create/preview` 下载候选，或调用 `/diagrams/create/confirm` 一次性保存候选。确认核对同一份原始字节与 SHA-256。
- `quality.json` 保存计划、官方调用版本与摘要、素材绑定、拓扑和约束检查、首轮及最终视觉指标、修正记录和文件摘要。数值 `null` 表示未测量。图形、标签和线路的 XML 几何是服务端估计。官方 Viewer 的渲染测量保存在验收证据中。

## 回导与修改

- 预览上传参数为 `file`、`baseVersion`、可选 `pageId`。`/import/drawio` 是同一个预览入口。首次多页回导需要明确选择，绑定后续编沿用此页。默认上传上限 10 MiB，每页 5,000 cell、最多 32 页，压缩内容和合计展开都有界限。
- Patch 预览接受 `instruction` 或 `patch` 及 `intent=patch|restyle|relayout`。返回差异、警告、影响范围和 `confirmationToken`。预览令牌存在应用进程中，有效期 900 秒，提交时一次性消费。Apply 和 Commit 核对 `baseVersion`。
- `POST /drawio/convert` 接受 `format`（`xml`、`mermaid`、`semantic`、`plantuml`、`csv`）、`source`、可选 `name` 和 `layout`。语义源为 JSON 对象，其他源为字符串。响应直接附加 `.drawio`，`X-Drawio-Warnings` 标识上游转换提示。仅 Viewer 能完成的格式返回 HTTP 415。
- `GET /shapes/search` 先从官方获取最多 50 个关键词结果，再执行库别、收藏和分页筛选。空关键词浏览同源目录和个人库。现有素材 ID、收藏、偏好和 SVG 的存储保持兼容。新增官方形状的缩略图覆盖由已生成预览决定。

## 快照与事务

SQLite 管理图纸、当前指针、版本索引、素材偏好和 AI 任务元数据。版本目录 `diagrams/<id>/vNNNN/` 保存 `graph.json`、`diagram.drawio`、`manifest.json`，可附 `source.drawio`、`patch.json`、`visual-state.json`、`quality.json`。原有版本下载可以独立读库。

写入在同一文件系统的暂存目录完成并原子发布，SQLite 按父版本更新当前指针。可处理的失败回收未索引目录。进程硬中断仍可能在文件发布和 SQLite 提交之间产生孤立目录。备份需包含 SQLite 和全部图纸快照。[版本事务](../backend/app/storage/versions.py) · [部署](09_DEPLOYMENT.md)
