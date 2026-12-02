# 现行技术决策

| 编号 | 决策 | 依据 |
|---|---|---|
| D-01 | 官方 drawio-mcp 是唯一绘图引擎。Studio 启动时必须建立 Tool Server 和 App Server 的 stdio 会话。绘图在官方服务故障时返回明确错误 | 2026-12-02 引擎替换实施任务 · [集成源码](backend/app/services/mcp.py) |
| D-02 | Tool Server 承担形状搜索、XML 布局、正交路由与分页。App Server 承担 Semantic 及有服务端 XML 的格式转换 | [上游契约与验证](IMPLEMENTATION_REPORT.md#官方工具及实际出口) |
| D-03 | GraphDocument 和 GraphPatch 保留业务语义、校验及版本事务。模型提供意图，几何和线路由官方工具计算。独立格式保留原生文件交付 | [契约](docs/02_GRAPH_AND_PATCH.md) |
| D-04 | 原生 `.drawio` 可下载并用 Windows Desktop 编辑。Desktop XML 提供图形事实，续编只改授权范围并保留非目标页和保护对象 | [架构](ARCHITECTURE.md) |
| D-05 | 版本写入通过 `baseVersion`、预览和确认。回滚创建新版本。现有 SQLite、图纸文件和素材继续使用既有存储契约 | [API 和存储](docs/04_API_AND_STORAGE.md) |
| D-06 | 明确设备数量逐台表达。物理关系、IP、接口和端口以已确认输入为准。未知类型和不明确配对供用户复核 | [语义检查](backend/app/graph/validate.py) · [原文复核](backend/app/llm/draft_review.py) |
| D-07 | 上游安装固定 Git 提交及官方资源摘要。Compose 构建阶段取得依赖，运行中使用镜像内产物。密钥从部署环境注入，文件工具只访问暂存目录 | [部署](docs/09_DEPLOYMENT.md) |
| D-08 | 公开模型端点接收必要的抽象语义，显式地址按现有逻辑脱敏。包含真实业务内容的部署使用受信任端点 | [模型适配](backend/app/llm/adapter.py) |
| D-09 | DrawingPlan 引用 Graph 摘要。AUTO 调用官方 ELK，PRECISE 使用显式坐标或有限模板槽位，再经官方 XML 工具处理。模板容量或硬约束冲突需返回具体对象 | [计划](backend/app/services/drawing_plan.py) |
| D-10 | 官方结果须通过语义和硬约束关口。视觉修正限定授权边，最多两轮。创建候选的严重视觉提示经用户确认后保存同一份原生文件 | [质量](backend/app/services/drawing_checks.py) · [API](docs/04_API_AND_STORAGE.md) |
| D-11 | 固定语料分别统计模型草稿、确认、正式交付及绕过 LLM 的 Graph。图标真值、官方 Viewer 渲染、容器与 Windows 实机分别留证 | [验收手册](docs/10_VERIFICATION_MANUAL.md) |

业务约束不满足时由 Studio 返回冲突。专项能力范围、离线容器和实机证据见 [当前状态](CURRENT_STATUS.md)。
