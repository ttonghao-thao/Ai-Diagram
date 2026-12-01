# 官方 drawio-mcp 能力核查

核查于 2026-12-02 完成。上游默认分支的提交为 `b7941af5541ba45edb72d6db164302294bf6cb40`，与项目固定快照一致。项目运行链路没有 MCP 初始化、发现、调用或资源客户端，也没有对外 MCP 服务。可选的素材搜索和路由调用了上游源码。XML 修复由独立 Renderer CLI 调用。V1.3 对运行边界的要求见 [D-11](../DECISIONS.md#产品与绘图)。[固定上游工具文档](https://github.com/jgraph/drawio-mcp/blob/b7941af5541ba45edb72d6db164302294bf6cb40/docs/tool-server-tools.md) · [固定上游 App 文档](https://github.com/jgraph/drawio-mcp/blob/b7941af5541ba45edb72d6db164302294bf6cb40/docs/app-server-tools.md)

## Tool Server

固定版本 `@drawio/mcp 1.13.1` 默认公开 8 个工具。下表的产品状态与对应上游工具是否可独立运行是两项证据。

| MCP 工具 | 上游行为 | Ai-Diagram 运行状态 |
|---|---|---|
| `open_drawio_xml` | 处理 draw.io XML，可选 ELK 后布局或 libavoid 路由，返回或打开编辑器链接 | 交付链自行生成文件和版本。复用上游 libavoid 核心及 CLI XML 修复，保留项目 ELK 管线。无工具调用或在线编辑器启动。 |
| `open_drawio_csv` | 将 draw.io CSV 交给编辑器链接 | 未集成。 |
| `open_drawio_mermaid` | 将 Mermaid 交给编辑器链接，流程图可选 ELK | 上游转换有离线试验。产品无 Mermaid 导入入口。 |
| `search_shapes` | 从形状索引搜索，支持上游的在线补充能力 | `SHAPE_SEARCH_ENGINE=official` 可复用固定源码的离线排名。Python 合并本地别名、个人素材、收藏与分页。线上素材补充未接入。 |
| `get_drawio_reference` | 返回 XML 或 Mermaid 编写参考 | 未集成。模型只接收本项目语义契约和相关上下文。 |
| `list_pages` | 从磁盘上的文件列出页 | 回导业务接口自行扫描并列出上传文件的页。 |
| `get_page` | 按 ID、名称或索引读取单页 | 回导自行读取所选页，使用 `pageId` 绑定预览和版本。无通用路径读取 MCP 工具。 |
| `set_page` | 对指定磁盘文件定向替换页 | 续编自行写出版本快照，保持非目标页原字节。无通用文件写工具。 |

## MCP App Server

固定版本 `@drawio/mcp-app 1.11.0` 默认公开 4 个工具，以及 Viewer UI 资源。

| MCP 工具或资源 | 上游行为 | Ai-Diagram 运行状态 |
|---|---|---|
| `create_diagram` | 支持传入 XML、Mermaid、PlantUML、CSV，提供转换与 Viewer | 产品使用自身的 GraphDocument → XML 路径。上游 Convert 仅做过样例试验。 |
| `create_semantic_diagram` | 默认可为明确要求快速或低开销的请求生成流程图、泳道图。部分其他图类可配置 | 上游 Semantic 在流程图、泳道图、ER 有离线试验。产品没有此工具或新增图类的正式语义契约。 |
| `search_shapes` | 为 App 提供形状搜索 | 复用相同的底层离线排名。项目未调用 App 协议。 |
| `get_drawio_reference` | 为 App 提供语法参考 | 未集成。 |
| `ui://drawio/mcp-app.html` | 嵌入式 Viewer，可用宿主工具参数、上下文、导出和打开编辑器操作 | 未嵌入。项目工作台保留素材选择、版本、下载与回导，由 Windows Desktop 编辑。 |

上游 README 另有插件、助手和 Desktop CLI 路径。它们独立于上述两个默认 MCP 清单。项目的发布链不依赖这些入口。[上游入口与安装方式](https://github.com/jgraph/drawio-mcp/blob/b7941af5541ba45edb72d6db164302294bf6cb40/README.md)

## 实测和复用证据

- 从固定提交单独启动两类官方 Server，使用 stdio 执行 `initialize`、`tools/list` 和 `tools/call`。进程禁网，Tool Server 的浏览器启动与在线素材助手关闭。Tool Server 的 8 个工具各调用一次成功。打开类产生编辑器链接，文件写入在临时两页文件中验证。App 的 4 个工具共 7 次代表调用成功，另通过 `resources/list` 和 `resources/read` 取得 Viewer HTML。在线托管端点的初始化在本次环境返回 HTTP 403，Viewer 浏览器交互、在线补图和可选图类未做协议验收。[原始探测记录](evidence/drawio_mcp_protocol_probe.json)
- 素材入口为 [MaterialService](../backend/app/services/materials.py) 与 [Shape Search](../renderer/src/shapes/search.ts)。路由由 [libavoid 本地适配](../renderer/src/routing/libavoidRouter.ts) 加载固定 Node/WASM。上游 XML 修复经 [CLI 适配](../renderer/src/drawio/xmlRepair.ts) 使用，常规导出和续编保留自己的 XML 实现。[固定文件与许可](../renderer/vendor/drawio-mcp/README.md)
- [页适配](../backend/app/importer/pages.py) 和应用 API 承担定向读取与版本更新。Semantic 和 Convert 的五个离线试验可产出 XML，现有回导缺少这些新图类的类型保真。是否扩展取决于正式语义及往返验收。[扩展试验数据](evidence/v1_3_strategy_trials.json)
