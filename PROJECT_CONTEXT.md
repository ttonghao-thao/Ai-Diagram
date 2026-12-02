# 项目上下文

Ai-Diagram 面向需要创建和维护网络拓扑与业务架构图的用户。通过工作台输入文字或 Graph JSON，经官方 drawio-mcp 生成原生 `.drawio`。用户在自己的 Windows draw.io Desktop 打开、编辑和保存，在工作台回导、核对差异并提交新版，后续可通过 GraphPatch 修改。

| 类别 | 当前范围 |
|---|---|
| 可管理版本的图纸 | 网络拓扑、业务架构。支持物理多边、端口与带宽、绝对与相对排布、主题、形状偏好 |
| 源格式转换 | 官方 Semantic、Mermaid、PlantUML、CSV 和 XML 文件交付，支持范围见 [当前状态](CURRENT_STATUS.md) |
| 素材 | 官方图标查询、用户 SVG、原生形状、组合素材库、收藏和设备偏好 |
| 模型 | 可关闭的 OpenAI-compatible 服务，开发测试可使用 Mock 语义适配器 |
| 工作台 | 单实例受控使用，Windows Desktop 承担编辑。实时协作、租户管理及网络探测在当前范围外 |

自然语言先形成可核对的 Graph 草稿。确认后的 Graph 经 DrawingPlan、官方素材匹配、布局和原生 XML 校验生成版本。视觉问题可下载候选文件后确认保存，原生 XML 和 Graph 快照分别记录外观与业务语义。

用户明确指令与 [决策](DECISIONS.md) 定义需求。[源码和契约](ARCHITECTURE.md) 定义当前行为。[状态](CURRENT_STATUS.md) 与 [实施记录](IMPLEMENTATION_REPORT.md) 记载验证结果、能力差距和验收边界。
