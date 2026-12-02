# 官方 drawio-mcp 架构

## 部署与模块

Compose 运行一个 Studio 服务。FastAPI 的生命周期托管两个必需的官方 Node.js 进程。上游 Tool Server 使用原生 stdio，App Server 使用 `--stdio`。两个进程在同一容器内管理，便于安全共享分页暂存文件，且无需发布 MCP 端口。

| 职责 | 实现 |
|---|---|
| HTTP、工作台、领域错误与健康 | [FastAPI](backend/app/main.py) · [React 工作台](frontend/src/App.tsx) |
| MCP 初始化、工具发现、JSON Schema、心跳和重连 | [MCP 客户端](backend/app/services/mcp.py) |
| 官方工具结果解码、格式转换、分页 | [drawio 工具适配](backend/app/services/drawio_tools.py) |
| Graph 和 Patch 校验、原文核对与绘图计划 | [Graph 校验](backend/app/graph/validate.py) · [原文复核](backend/app/llm/draft_review.py) · [DrawingPlan](backend/app/services/drawing_plan.py) |
| 官方工具编排、主题和最终质量 | [绘图任务](backend/app/services/diagram_changes.py) · [StyleProfile](backend/app/services/graph_presentation.py) · [质量检查](backend/app/services/drawing_checks.py) |
| 素材、收藏、个性化设备偏好 | [素材服务](backend/app/services/materials.py) |
| 安全解析、视觉来源、定向写入与历史 | [XML 解析](backend/app/importer/xml_parser.py) · [视觉状态](backend/app/importer/visual.py) · [局部编辑](backend/app/importer/xml_edit.py) · [版本库](backend/app/storage/versions.py) |

## 生成与回导

1. LLM 生成结构化草稿。先检查 Schema、引用、ID、分组与边方向，再核对原文。可完整识别的明确句式支持补漏、纠正错连和处理否定。含糊关系留给用户确认。Graph JSON 从结构和领域校验直接进入计划。
2. DrawingPlan 记录语义摘要、约束、范围、主题与模板。StyleProfile 将官方绑定的尺寸、比例、字体、组框和边型写入 `mxGraphModel`。行业图标按语义及主题匹配真实官方候选，显式选图和个人素材优先。
3. AUTO 使用 `open_drawio_xml` 的 ELK 方向选项。PRECISE 使用显式坐标或定版槽位，并以官方 XML 工具完成归一化。遇到可改善的视觉问题时，单独调用官方 libavoid，最多两轮且限定可修改线路。直线、固定几何与手工折点参与保护检查。
4. 后端接受结构化 XML 或官方 `#R` 的有界解码结果，检查实际对象、端点、显示值、样式、容器和几何。质量报告保存计划、工具摘要、修正指标和文件 SHA-256。视觉问题可先下载候选文件，确认后将相同字节提交到版本库。
5. 回导和 Patch 从目标页及当前版本出发，经官方 `list_pages`、`get_page` 读取暂存内容。定向修改核对未知对象、端点、位置、样式和折点。官方 `set_page` 写目标页，版本库按 `baseVersion` 发布并保留非目标页原字节。

## 转换与素材边界

- Mermaid、CSV 工具的 `#create` fragment 装载源文本。Studio 本地取出源文本交给 App Server `create_diagram` 取得可编辑 XML。流程图 ELK 选项按 App Server 给出的方向转交 Tool Server 执行。PlantUML 经过 App Server 的 headless 转换。流程图和泳道图语义输入经过 `create_semantic_diagram`。
- 对 Viewer 独有能力返回明确的格式错误，语法参考通过 `get_drawio_reference` 提供。源格式转换单独交付文件。可管理版本的网络和业务范围使用 Graph 与 Patch。
- 官方安装目录中的同源元数据供空查询浏览及稳定 ID 精确查找。关键词检索使用 `search_shapes` 排名。个人素材保存在已有 SQLite 表，应用负责收藏筛选、偏好、导入和导出。
- 工具日志关联 `request_id`、官方服务及版本、工具、结果、耗时和输入输出摘要。HTTP 503 表示官方服务未就绪，504 表示调用超时，502 表示官方输出失败，409 表示语义或布局冲突。验收中的 Chrome 官方 Viewer 直接读取保存文件并测量渲染坐标。[当前状态](CURRENT_STATUS.md)
