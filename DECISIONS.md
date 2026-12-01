# 已确认技术决策

本表维护仍有效的约束和设计方向。已实现程度以及暂时的兼容默认值见 [当前状态](CURRENT_STATUS.md)。纠偏经过见 [历史纠偏](LESSONS_LEARNED.md)。

## 产品与绘图

| 编号 | 当前要求 | 依据 |
|---|---|---|
| D-01 | 原生 `.drawio` 为交付，节点、组、文字和连线独立可编辑。独立的 Windows draw.io Desktop 负责打开、编辑和保存 | [原始范围 D-01、D-06](docs/archive/00_SCOPE_AND_DECISIONS.md#3-已确定的设计决策不得擅自改变) |
| D-02 | 服务端负责文件生成、下载、上传与版本。服务端操控 Windows GUI、服务器部署 draw.io、全功能 Web 画布、PPTX、VSDX 和 EDDX 产品输出在当前范围外 | [原始范围](docs/archive/00_SCOPE_AND_DECISIONS.md) · [V1.3 §1](docs/archive/13_V1_3_OPTIMIZATION_PLAN.md#1-执行摘要) |
| D-03 | LLM 只产出 GraphDocument 或 GraphPatch 的语义内容。由程序决定 XML、几何、布局、样式校验及版本写入 | [图契约](docs/02_GRAPH_AND_PATCH.md) |
| D-04 | ELK.js 承担首次自动层级布局。点位、组与边的局部调整优先保留手工布局和锁定约束 | [原始范围 D-04](docs/archive/00_SCOPE_AND_DECISIONS.md#3-已确定的设计决策不得擅自改变) |
| D-05 | GraphDocument 为语义主模型。Desktop 回存后，原始 XML 连同 ID 映射和视觉状态是图形事实。继续编辑定向更新受影响 cell | [原始范围 D-05、D-10](docs/archive/00_SCOPE_AND_DECISIONS.md#3-已确定的设计决策不得擅自改变) |
| D-07 | Graph 确定性链路支持关掉模型运行，保留 Mock 与 OpenAI-compatible 适配，绘图与 GPU 解耦 | [原始范围 D-07](docs/archive/00_SCOPE_AND_DECISIONS.md#3-已确定的设计决策不得擅自改变) |
| D-08 | 修改使用基线版本检查和预览、确认机制。历史快照不覆盖。未知 cell 保留或明确拒绝会破坏它的操作 | [原始范围](docs/archive/00_SCOPE_AND_DECISIONS.md) |
| D-09 | 物理连接、IP、接口和端口以明确来源为准。明确数量逐台表达。类型不明用通用设备，未经确认的多对多配对需提示 | [原始范围](docs/archive/00_SCOPE_AND_DECISIONS.md) · [数量纠偏证据](docs/archive/IMPLEMENTATION_REPORT_2026-12-01.md#18-自然语言拓扑中的设备数量) |
| D-11 | V1.3 在 React、FastAPI、Node Renderer 与 SQLite/文件边界内复用固定上游组件。MCP 协议和对外服务端属于独立课题。高级图纸类型先经过专属语义及回读验证 | [V1.3 §3、§6](docs/archive/13_V1_3_OPTIMIZATION_PLAN.md) |

## 数据与部署

- 宿主机持久化图纸库和日志，具体绑定与配置集中维护在 [部署手册](docs/09_DEPLOYMENT.md)。模型端点、模型名和凭据通过服务端环境配置。
- 禁止记录密钥、账号凭据和完整内部拓扑。含真实内部拓扑的部署使用可信服务与最少必要输入。XML 禁用 DTD 和外部实体，控制上传和解压资源。
- 正式验收分开记录自动化、浏览器、隔离容器、目标部署与真实 Windows Desktop。手工编辑、保存和回导必须实际验证。[验证手册](docs/10_VERIFICATION_MANUAL.md)

## 文档变更

新决策附来源和兼容性影响。被替代的决策转入归档或标注替代条目。核查结果进入对应权威文档，暂未决定的事项留在状态台账。
