# 当前实现与验收状态

基于 V1.3 代码提交 `7f8aee08c1f81dd176f4dc06c3fdf568e039a220` 和 2026-12-02 核查。用户已确认的边界另见 [技术决策](DECISIONS.md)。完整执行口径见 [验证手册](docs/10_VERIFICATION_MANUAL.md)。

## 已实现与已验证

| 能力 | 实际证据与边界 |
|---|---|
| 图纸生成和工作台 | 网络拓扑、业务架构、Graph 1.0/1.1、ELK 布局、可编辑原生 XML、主题、三机房模板、草稿图标选择、素材库、图纸历史与下载有代码及本地测试。临时 Uvicorn 实际响应工作台、生成和下载请求。 |
| 定向回导、续编、回滚 | 自动化覆盖压缩页、目标页、非目标页字节、坐标、手工折点、未知 cell、版本冲突、失败回收、Patch 范围和布局锁定。已有本机 Chrome 完成多页回导、提交和主题修改证据。 |
| 上游复用和质量 | 断网对照中 6 张 Graph 各运行三种路由配置，18 次均通过结构与 XSD 检查，节点几何、ID、分组及端点一致。密集障碍样例碰撞由 2 降到 0，折点由 1 增到 5。三机房样例的 32 处严格内部交叉未改善。官方搜索及 libavoid 可选，兼容引擎为默认值。 |
| 原生图标预览 | 已在本机 Chrome 实际验过 `aws4.change_set` 的内联 PNG 解码与收藏。固定索引与预览在断网部署中也有验证。 |
| 部署与持久化 | 已有隔离 Linux arm64 的 Compose 构建、启动、宿主机数据和日志绑定、保留旧卷迁移、容器重建和断网下载证据。目标服务器部署仍待验收。 |

回归结果为后端 133 项通过（Starlette/AnyIO 1 条弃用提示）、Renderer 72 项通过、Frontend 构建通过，6 份 Graph 和 1 份预制 XML 检查通过。上游 11 项固定文件摘要一致。浏览器、隔离 Docker 与路由细节可追查历史执行命令和哈希。[路由数据](docs/evidence/v1_3_routing.json) · [V1.3 阶段实测](docs/archive/IMPLEMENTATION_REPORT_2026-12-01.md#23-v13-分阶段实现与验证2026-12-01) · [旧卷迁移证据](docs/archive/IMPLEMENTATION_REPORT_2026-12-01.md#19-docker-宿主机数据和日志目录2026-11-26)

## 真实模型验收

唯一模型为阿里云 MaaS `qwen3.7-flash`，使用固定真值和业务原文复核，兼容 `json_object`，供应商默认推理设置。每个 HTTP 请求超时 60 秒，适配器配置最多两次语义修复。模型测试只使用合成样例。

| 语料 | Schema / 语义校验 / 渲染 | 节点 F1 | 边 F1 | Patch |
|---|---|---:|---:|---|
| 基础集 | 30/30 · 30/30 · 30/30 | 82.3%（72 匹配、15 多、16 缺） | 85.7%（45 匹配、7 多、8 缺） | 2/3，主题修改 `M03` 返回 `SCHEMA_INVALID` |
| 附加复杂集 | 2/2 · 2/2 · 2/2 | 100%（13/13） | 100%（10/10） | 无此类样本 |

基础集验收低于 V1.3 建议的节点及边 F1 98%。基础集有 3 次提示确认，复杂集 2/2 提示确认。固定真值的名称、类型、端点比较将 `L03`、`L21` 各记一条未匹配的物理边，`L21` 未提示确认。证据只保存汇总，仍需复核名称差异与实际连线错误。非兜底素材覆盖为基础集 72/87、复杂集 13/13，明确指定图标的 ≥98% 准确率尚无真值测量。基础集生成耗时中位数 31.6 秒，耗时包含重试和本地渲染。[基础集](docs/evidence/v1_3_qwen37_flash_base.json) · [复杂集](docs/evidence/v1_3_qwen37_flash_complex.json)

另有真实 REST 冒烟。短 JSON Schema 探针成功。完整 GraphDocument 原生响应收到 HTTP 400，适配器切换 `json_object` 后解析、创建、导出均 HTTP 200。原生 GraphPatch 在改名样例上一次成功，预览和应用通过，边和旧版下载字节一致。完整 GraphDocument 被拒绝的具体参数待核实。默认使用 `json_object`，部署时显式指定模型。[供应商探针](docs/evidence/v1_3_qwen37_flash_probe.json) · [REST 冒烟](docs/evidence/v1_3_qwen37_flash_api.json)

## 尚未充分验证与设计状态

| 状态 | 能力或事项 |
|---|---|
| 实现，待真机验收 | Windows Desktop 的打开、选中、拖动、保存、多页压缩回导、续编和回滚仍为 BLOCKED。目标服务器安装、原部署升级及生产负载尚待验证。 |
| 实现，覆盖有限 | 个人组合素材可导入、保存、导出和预览，完整的组合插入交互未实施。任意第三方 `.drawio` 及外部 stencil 往返、一般复杂路网、明确图标准确率均需专门用例。 |
| 试验或评估 | 官方 Semantic / Convert 已产出流程图、泳道、ER、Mermaid 与 PlantUML 时序图的试验 XML。业务类型注册、正式导入、对象语义和往返策略未实施。MCP 协议、在线 Icon Resolver、对外 MCP 门面尚未接入，详情见 [MCP 能力核查](docs/MCP_CAPABILITY_AUDIT.md)。 |
| 暂缓或取消 | Windows 自动同步和图片识别超出当前范围。Excel/CSV 业务导入属于待确认的增强。Portal 的模型设置曾实现并由 Git 回退。当前继续服务端配置。EDDX 保留可行性历史，画布或新导出格式等范围见 [D-02](DECISIONS.md#产品与绘图)。 |

## 风险与建议

| 风险及影响 | 可核对依据 | 建议方向 |
|---|---|---|
| 无应用级鉴权，素材偏好是实例级，图纸缺少用户间隔离 | [启动与路由](backend/app/main.py) · [素材服务](backend/app/services/materials.py) | 受控边界运行。若批准公网或多用户场景，再明确认证、权限及租户模型 |
| 公开模型端点可接收必要语义。显式 IP 已脱敏，设备名称和关系仍可能敏感 | [模型适配](backend/app/llm/adapter.py) | 真实数据使用经确认的可信端点，验收明确各类请求允许外发的字段 |
| 确认令牌存单进程，会在重启、超限或跨 worker 时失效。直接创建 Graph 认为调用方已确认输入 | [API 与存储](docs/04_API_AND_STORAGE.md#回导与修改) · [图纸入口](backend/app/api/diagrams.py) | 单 worker 维持现有合同。需要水平扩展时验证预览存储与消费事务，同时核对模型草稿的确认边界 |
| 磁盘快照名先发布，SQLite 再索引，进程硬中断可能有孤儿版本。表中保存绝对路径，备份恢复依赖运行路径 | [版本库](backend/app/storage/versions.py) · [部署](docs/09_DEPLOYMENT.md#4-数据备份与升级) | 做中断恢复和跨目录恢复演练，再决定恢复扫描与路径迁移策略 |
| Python 与 Renderer 以子进程和文件交换，有超时、临时目录和读取限额。输出落盘前无硬限额，异步路由中同步调用可能影响并发。SQLite 缺显式应用关闭钩子 | [Renderer 桥](backend/app/services/renderer.py) · [启动](backend/app/main.py) | 先测并发、临时磁盘和长请求，再决定隔离策略及连接生命周期 |
| 健康探针证明进程返回和 CLI 文件存在。`ai_jobs` 记录任务元数据，表持续增长，缺查询与清理接口。仓库暂无持续构建工作流、前端专门测试套件和生产指标闭环 | [启动](backend/app/main.py) · [SQLite](backend/app/storage/db.py) | 部署验收加入真实生成下载。按生产需求建立只读探针、指标或持续回归 |
| 构建上下文会带入未排除的运行快照。前端全量 npm 审计有 `vite` 1 高危、`esbuild` 1 中危，前端和 Renderer 的生产依赖审计均为 0 | [Docker 配置](.dockerignore) · [前端锁文件](frontend/package-lock.json) | 从干净检出构建。安排依赖升级与构建回归，开发服务只做本机联调 |
| 手绘且缺少 `aiKind` 的边依赖箭头与样式识别，超长组标题、密集拓扑标签仍可能存在外观问题 | [XML 语义映射](backend/app/importer/model_map.py) · [旧台账 S-3、F-1、F-2](docs/archive/11_OPEN_ISSUES.md) | 用真实 Desktop 回存补代表样例。保留用户手工精修与差异审核 |
| 后端、Renderer 和 JSON Schema 各自承担运行边界的校验，多份语义表示在字段扩展时可能漂移 | [契约与适配](docs/02_GRAPH_AND_PATCH.md) · [用例](backend/tests/test_schema_models.py) | 保留校验边界，用相同 fixtures 验证字段、往返和旧版兼容 |

## 冲突与待核实

| 冲突或缺口 | 影响与处理 |
|---|---|
| V1.3 提出两轮有限视觉修复与 XSD 质量闭环。现实现为局部路由的有限候选尝试，XSD 是独立验证选项 | 常规 REST 不以 XSD 通过为提交条件。按 [V1.3 §7.2](docs/archive/13_V1_3_OPTIMIZATION_PLAN.md#72-质量检查与有限修复) 保留需求，对照已有保真和路由数据评估完善范围。 |
| V1.3 是产品实施版本，运行时 OpenAPI 仍声明 `1.2.0`，REST 路径为 `/api/v1` | 对依赖 API 元数据的使用者分别说明发布版本与接口版本。版本标识调整需单独评审。[运行入口](backend/app/main.py) |
| Python 打包元数据声明 ≥3.9，当前仓库核查证据覆盖 3.11 容器和 3.12 开发环境 | 部署手册给出证据覆盖的版本，其他版本待验证。[元数据](backend/pyproject.toml) |
| 原始 Phase 0 的 Windows 手工闸门尚未验收，后续阶段已有代码和历史交付 | 历史记录说明阶段继续实现，Windows 的总体验收仍待实机。早期完整对话不可访问，未证实的授权细节保持待核实。[阶段记录](docs/archive/IMPLEMENTATION_REPORT_2026-12-01.md#9-phase-1完整首次生成工作流2026-11-21-交付) |

优先完成 Windows Desktop 与目标部署验收，随后复核基础集的连线差异和主题 Patch 失败，补可重复的图标准确率证据。待语义及回读要求确认，再评估新增图类或 MCP 协议门面。
