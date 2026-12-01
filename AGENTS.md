# Ai-Diagram 开发入口

## 每轮读取

1. 先读本文件和 [项目上下文](PROJECT_CONTEXT.md)。以本轮明确指令和对应的 [已确认决策](DECISIONS.md) 为需求依据。
2. 按下表查相关章节，随后核对实际入口、调用链、配置和测试。接续工作或交付时读 [当前状态](CURRENT_STATUS.md)，有历史争议时读 [历史纠偏](LESSONS_LEARNED.md) 对应条目。
3. [历史归档](docs/archive/README.md)、证据 JSON、完整测试清单和上游文档按需查阅。只有需要追溯原方案、复现或核对阈值时才加载相关文件。

| 任务 | 读取入口 |
|---|---|
| 模块职责、数据流或架构评审 | [架构](ARCHITECTURE.md) |
| Graph、Patch 或模型语义 | [语义契约](docs/02_GRAPH_AND_PATCH.md)，再读对应 [Schema](contracts/) |
| 布局、样式、XML 或回导 | [绘图和 XML 适配](docs/03_DRAWIO_ADAPTER.md) |
| REST、版本存储或兼容 | [API 与存储](docs/04_API_AND_STORAGE.md) |
| MCP 或上游复用 | [MCP 能力核查](docs/MCP_CAPABILITY_AUDIT.md) |
| 部署、迁移或验收 | [部署](docs/09_DEPLOYMENT.md)、[验证手册](docs/10_VERIFICATION_MANUAL.md) 中对应章节 |

## 长期规约

- 生产系统按既有边界演进。修改前定位实现与受影响模块，跨模块工作按阶段验证。变更 Schema 或 API 前说明兼容性影响，同步契约、样例和测试。
- 核心流程为 GraphDocument 或 GraphPatch → 确定性布局 → 原生 `.drawio` → Windows Desktop 编辑与回导。模型只提供语义。对未确认的物理连接、IP、接口或端口保留歧义。
- 原始 XML、稳定 ID、未知 cell、受保护坐标和手工折点保真。版本写入遵守 `baseVersion`、预览与确认约束。上传限制体积、页数、cell 和解压，禁用 DTD 和外部实体。
- 密钥只走环境或临时进程输入，日志避免完整内部拓扑与凭据。通过测试、构建、隔离容器和 Windows 实机是不同证据。交付记录写实际命令、结果和遗留项。
- 需求、决定、纠偏、进度分别更新对应权威文档。过期内容移到归档，每次交付检查重复描述和链接，定期复查上下文体积。发现需求与实现冲突时，在 [当前状态](CURRENT_STATUS.md#冲突与待核实) 记录来源、影响和解决方向。
