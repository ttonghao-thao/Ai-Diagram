# V1.3 实施与上下文治理报告

2026-12-02，基于 V1.2 的 `df9a3f89ed615dc48c27ec90c8d840abbbc362b8`。V1.3 实现记录在 `7f8aee08c1f81dd176f4dc06c3fdf568e039a220`，包含固定官方搜索、离线路由、XML 修复 CLI、多页选页续编、任务范围、可选模型响应格式、质量指标和原生素材内联预览。后续治理只整理知识、证据与历史交付工具。服务和业务逻辑沿用该提交。

## 文档变化

统计按仓库 Markdown 的 UTF-8 原始字节，涵盖模块和上游说明。有效体积排除 `docs/archive/`，证据 JSON 不计入。最小启动阅读量由旧 AGENTS 规定的 Markdown 清单与新入口两份 Markdown 比较，Schema 和 fixtures 的按需读取未计入。

| 指标 | 治理前 | 治理后 |
|---|---:|---:|
| Markdown 总数 | 23 | 31 |
| 有效 Markdown 数 | 23 | 19 |
| 有效 Markdown 字节 | 188,539 | 62,583 |
| Markdown 总字节（含历史） | 188,539 | 202,961 |
| 最小启动阅读字节 | 51,168 | 4,570 |

有效体积减少 **66.8%**，最小启动阅读量减少 **91.1%**。总量因完整保留历史和新增专题证据索引而增加。

- 新增 [项目上下文](PROJECT_CONTEXT.md)、[当前架构](ARCHITECTURE.md)、[已确认技术决策](DECISIONS.md)、[历史错误与纠偏](LESSONS_LEARNED.md)、[当前状态](CURRENT_STATUS.md)、[官方 MCP 核查](docs/MCP_CAPABILITY_AUDIT.md) 和 [归档索引](docs/archive/README.md)。
- 合并旧架构、风险和状态信息，由上述文档分别承接。整理 [AGENTS](AGENTS.md)、[README](README.md)、图契约、XML、API、部署和验证共五份专题手册，以及 [前端](frontend/README.md)、[部署目录](deploy/README.md)、[SVG 图标](renderer/assets/icons/README.md)三份入口说明。本报告接替旧根报告。
- 归档 11 份 Markdown，即旧起步说明、旧长报告及原 `docs/00,01,05,06,07,08,11,12,13`。同归档初始交付包清单与校验器及 5 份旧模型证据。V1.3 附件原文与归档逐字节一致。[归档清单](docs/archive/README.md)

## 核查结果

- 继续使用 GraphDocument/GraphPatch、ELK、原生 `.drawio`、独立 Windows Desktop 和 SQLite/文件快照。LLM 仅产出语义。固定组件在既有绘图、导入与版本边界内复用。未知 cell、手工位置和未确认物理关系有保真或确认约束。[技术决策](DECISIONS.md)
- 整理 12 条有证据的纠偏，涉及 V1.3 实施范围、容器缺包及路径覆盖、模型提示与字段、设备计数、回存与边样式、图标和预览、模型格式及嵌套组排序。早期对话不全，Portal 配置回退的原因待核实。[纠偏台账](LESSONS_LEARNED.md)
- 官方 Tool/App 独立 stdio 实测 8/8 和 4/4 工具，产品无 MCP 协议连接。官方托管端点在本次环境返回 403，Viewer 实际交互未验。产品复用固定算法，并自行处理文件与版本。[MCP 审计](docs/MCP_CAPABILITY_AUDIT.md)
- 远程 qwen3.7-flash 跑完 30 条生成、3 条 Patch 和 2 条独立复杂样例，基础组虽均可渲染，节点/边 F1 与 Patch 仍有差距。短 Schema、GraphDocument 回退和真实原生 GraphPatch 分别做了请求验证。[模型结果](CURRENT_STATUS.md#真实模型验收)
- 交付验证使用 `npm --prefix renderer test`（72 通过）、`.venv/bin/python -m pytest backend/tests -o addopts='' -q`（133 通过、1 条弃用提示）、`npm --prefix frontend run build`、`scripts/validate_fixtures.py`、固定文件摘要校验、断网路由/XSD 对照与临时 Uvicorn 生成下载。通过其余命令和环境说明可复验。[验证手册](docs/10_VERIFICATION_MANUAL.md)

## 持续维护和后续事项

从 AGENTS 和项目上下文起步，按任务读取对应权威章节与源码。Git 记录、归档和 JSON 证据用于专项追溯。需求、决策、纠偏和验证各更新对应文档，失效内容移入归档。阶段交付时核对状态和链接，定期检查规模和重复。

优先补 Windows Desktop 多页回导闭环、目标部署和恢复验证。再复核模型连线差异、主题 Patch 失败和图标准确率。发布范围已冻结在当前架构内。预览状态、无鉴权、版本崩溃恢复、监控、依赖以及两轮修复与 XSD 的实施差异均有证据及建议，按状态台账排期。[架构风险](CURRENT_STATUS.md#风险与建议) · [冲突及缺证据](CURRENT_STATUS.md#冲突与待核实)
