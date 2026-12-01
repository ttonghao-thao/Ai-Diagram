# 当前架构

本文件描述当前代码的组件和数据流。产品范围见 [项目上下文](PROJECT_CONTEXT.md)，需求约束见 [已确认决策](DECISIONS.md)。

## 部署和职责

Linux 宿主机用 Compose 运行一个 Studio 容器。FastAPI 提供 REST 和 React/Vite 静态资源，并按需启动 Node/TypeScript Renderer 子进程。SQLite 与版本文件都落在持久化路径上。Windows 浏览器通过文件上传下载与独立 Desktop 交换图纸。

| 组件 | 职责与源码 |
|---|---|
| React 工作台 | 图纸生成、文本/JSON 草稿、节点和同类批量选图、模板、导入、Patch、主题、素材库、质量和版本。[入口](frontend/src/App.tsx) · [REST 客户端](frontend/src/api.ts) |
| FastAPI | 请求解析、错误封套、图纸和素材编排。端点模型由 Pydantic 管理。[启动](backend/app/main.py) · [接口分组](docs/04_API_AND_STORAGE.md#入口) |
| 语义核心 | GraphDocument/Patch 类型、引用与约束、Patch 预演。LLM 提供候选，原文复核处理明确数量、连接和待确认关系。[图校验](backend/app/graph/validate.py) · [Patch](backend/app/graph/patch.py) · [模型适配](backend/app/llm/adapter.py) · [原文复核](backend/app/llm/draft_review.py) |
| Renderer | 主题样式和素材解析、ELK 布局、局部安排、受控路由、原生 XML 生成和质量报告。Python 通过暂存文件及受限子进程调用。[子进程适配](backend/app/services/renderer.py) · [CLI](renderer/src/cli.ts) |
| 导入与定向改写 | 安全解压和解析、语义映射、差异、视觉状态、目标页及 cell 更新。独立页面能力在 Python 中实现。[导入入口](backend/app/api/imports.py) · [改写编排](backend/app/services/diagram_changes.py) · [选页](backend/app/importer/pages.py) |
| 状态和存储 | SQLite 管理图纸、版本、素材、偏好与 AI 任务元数据。文件快照保存语义、原生图形和检查结果。[SQLite](backend/app/storage/db.py) · [版本库](backend/app/storage/versions.py) |

上游 drawio-mcp 的部分算法以本地固定组件使用。MCP Tool Server、App Server 及项目的覆盖证据集中维护在 [MCP 能力核查](docs/MCP_CAPABILITY_AUDIT.md)。

## 数据流

1. **首次生成**时，文本经 `parse` 产生带警告的草稿，显式 Graph JSON 直接校验。提交图纸后按设备类型、用户素材和主题解析样式，布局并生成原生 XML。程序回读对齐 Graph 和位置，经质量检查再写版本。
2. **Desktop 回导**从文件和 `baseVersion` → 安全解析与差异 → 确认令牌 → 保存新版 Graph、视觉状态和 XML。首次多页回导以选定 `pageId` 建立语义映射，后续编辑仍以该页为目标。
3. **增量修改**由 LLM 或客户端提交 GraphPatch → 语义验证、影响范围和布局 → Python 在当前 XML 修改相应 cell → 检查拓扑、未知对象、坐标和折点 → 确认写版本。回滚复制指定历史快照为新版本。
4. **样式与质量检查**采用明确规则。显式素材、受保护样式、主题和通用图形经本地规则解析。局部路径候选可以使用 libavoid。质量报告区分可交付的视觉告警与阻断拓扑或保真错误。[绘图和 XML 适配](docs/03_DRAWIO_ADAPTER.md)

## 边界与依赖

- Graph Schema 是列举与约束来源，Pydantic 和 TypeScript 镜像用于各自运行边界。行为和结构同步检查见 [后端模型测试](backend/tests/test_schema_models.py) 与 [Renderer 校验](renderer/src/validate.ts)。
- 启动配置是环境变量。部署行为和默认值以 [启动配置源码](backend/app/config.py)、[Compose](deploy/compose.yaml) 及 [部署手册](docs/09_DEPLOYMENT.md) 为准。
- 模型网络调用可独立关闭，绘图、素材检索与文件处理可以断网运行。可选 `SHAPE_SEARCH_ENGINE=official`、`ROUTING_ENGINE=libavoid|auto`、`LLM_RESPONSE_FORMAT=json_schema` 各自保留兼容路径。
- 项目当前只有单实例工作台能力，项目表和任务表不等同于独立项目管理、鉴权或监控服务。[架构风险](CURRENT_STATUS.md#风险与建议)
