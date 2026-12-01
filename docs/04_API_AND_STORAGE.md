# REST API 与版本存储

## 入口

应用启动后在 `/api/docs` 和 `/api/openapi.json` 提供实际接口定义。业务 JSON 的成功封套为 `requestId` 与 `data`，域错误经 `error.code`、`message` 和可选 `details` 返回。下载、缩略图和健康接口按各自格式响应。

| 分组 | 关键路径（业务前缀 `/api/v1`） | 权威实现 |
|---|---|---|
| 草稿和图纸 | `POST /diagrams/parse`、`GET/POST /diagrams`、`GET /diagrams/{id}`、`POST /diagrams/{id}/validate` | [图纸路由](../backend/app/api/diagrams.py) |
| 布局和历史 | `POST /diagrams/{id}/layout`、`POST /diagrams/{id}/quality`、`GET /diagrams/{id}/versions`、`POST /diagrams/{id}/rollback` | [图纸路由](../backend/app/api/diagrams.py) |
| 文件 | `GET /diagrams/{id}/export/drawio?version=N`、`POST /diagrams/{id}/import/preview`、`POST /diagrams/{id}/import/commit` | [图纸路由](../backend/app/api/diagrams.py) · [回导路由](../backend/app/api/imports.py) |
| 增量 | `POST /diagrams/{id}/patch/preview`、`POST /diagrams/{id}/patch/apply` | [Patch 路由](../backend/app/api/patches.py) |
| 素材 | 检索、详情、预览、缩略图、导入、提取、导出，以及主题和实例级素材偏好 | [素材路由](../backend/app/api/materials.py) |

`/health` 是 Compose 使用的存活接口，并报告 Renderer 入口文件是否存在。`/api/v1/health` 提供业务健康信息。检查健康路由之外，还需实际执行渲染和下载验证。[应用入口](../backend/app/main.py)

创建图纸的请求体直接传 GraphDocument。返回 `data.diagram.id` 和版本信息。布局、Patch 和回导接口各有独立请求封套，按对应路由提交。

## 回导与修改

- 回导表单为 `file`、`baseVersion` 和可选 `pageId`。`/import/drawio` 为兼容预览入口。首次多页需要明确页面，绑定后续编沿用该页。默认上传上限 10 MiB、每页 5,000 cell、每个压缩内容解码上限 6 MiB，多页最多 32 页。首轮多页另检查按上传上限计的合计解压量。[解析](../backend/app/importer/xml_parser.py) · [选页](../backend/app/importer/pages.py)
- Patch 预览接收 `instruction` 或 `patch`，可选 `intent=patch|restyle|relayout`。后两者分别限制到样式和布局。预览阶段验证基线和完整变更，返回影响及确认提示。Apply/Import Commit 使用 `confirmationToken` 和 `baseVersion`。回滚从历史内容创建新版本。
- 预览令牌存于进程内，每类最多 12 个，有效期 900 秒，提交时一次性消费。旧版本、过期或失效令牌按 `VERSION_CONFLICT` 处理。完整错误码定义见 [ErrorCode](../backend/app/schemas/api.py)。

## 快照与事务

SQLite 管理图纸元数据、当前版本指针、版本索引、素材与偏好、AI 任务记录。版本目录 `diagrams/<id>/vNNNN/` 保存 `graph.json`、`diagram.drawio`、`manifest.json`，在相关操作中添加 `source.drawio`、`patch.json`、`visual-state.json`、`quality.json`。

写入在同一文件系统的 staging 目录完成后原子重命名。SQLite 事务按父版本更新当前指针。进程内可处理的失败会回收已发布但未索引的目录。进程在文件发布与数据库提交之间中断仍有孤儿目录窗口。备份保存 SQLite 与整套快照。[版本事务](../backend/app/storage/versions.py) · [数据库](../backend/app/storage/db.py) · [运维](09_DEPLOYMENT.md)
