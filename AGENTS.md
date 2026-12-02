# Ai-Diagram 开发入口

## 每轮读取

1. 读本文件和 [项目上下文](PROJECT_CONTEXT.md)。以本轮明确指令和 [已确认决策](DECISIONS.md) 为需求依据。
2. 按任务定位实际 API、业务编排、MCP 工具、配置与测试。修改前标明受影响模块。跨模块任务先建立实施顺序并逐阶段验证。
3. 接续工作和交付时检查 [当前状态](CURRENT_STATUS.md) 与 [实施记录](IMPLEMENTATION_REPORT.md)。有历史争议时经 [纠偏记录](LESSONS_LEARNED.md) 和 Git 历史核对。

| 任务 | 读取入口 |
|---|---|
| 模块职责、数据流、绘图与 XML | [架构](ARCHITECTURE.md) |
| Graph、Patch 和模型语义 | [图契约](docs/02_GRAPH_AND_PATCH.md) · [Schema](contracts/) |
| REST、版本存储及兼容 | [API 和存储](docs/04_API_AND_STORAGE.md) |
| MCP 上游契约及交付证据 | [实施记录](IMPLEMENTATION_REPORT.md) |
| 部署、迁移与验收 | [部署](docs/09_DEPLOYMENT.md) · [验证手册](docs/10_VERIFICATION_MANUAL.md) |

## 长期规约

- 生产系统沿现有边界演进。绘图经官方 drawio-mcp 工具。上游源码、依赖与 ELK 文件的锁定和更新需要可复验。官方能力缺口进入状态台账。
- LLM 提取业务语义和素材意图。明确的数量逐台表达。连接、IP、接口和端口以明示来源为准。保留不明确的物理关系待确认。
- Graph 和 Patch 服务于业务校验、差异和版本。原始 XML、稳定 ID、未知 cell、受保护坐标、样式及手工折点须保真。写入遵守 `baseVersion`、预览和确认。
- DrawingPlan 定义 AUTO 或 PRECISE、官方工具及授权范围。固定槽位保持原 Graph 语义。视觉修正限官方工具与两轮，保留满足硬约束且有质量改善的结果。
- 文件处理限制体积、页数、cell 和解压，并禁用 DTD 和外部实体。MCP 文件工具只使用应用暂存文件。密钥走部署环境。日志记录工具、请求 ID、结果和耗时，业务图文与密钥留在数据边界内。
- 交付记录区分自动化、本机浏览器、隔离容器、目标部署和真实 Windows Desktop，保留实际命令和未验证项。现行文档同步更新，旧方案经 Git 历史追溯。
