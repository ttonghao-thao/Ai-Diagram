# 图模型、语义与 Patch

[GraphDocument Schema](../contracts/graph.schema.json) 与 [GraphPatch Schema](../contracts/patch.schema.json) 定义结构。Graph 1.0 与 1.1 均可输入，新增快照保存 1.1。可管理版本的图类为 `network_topology` 和 `business_architecture`。

- 节点、组、边使用全局唯一 ID。包含关系由 `groupId` / `parentId` 表达。物理边使用 `undirected`，同一设备对可有多个独立的边 ID。外部依赖、调用、数据和控制流各有语义类型。
- `sourcePort`、`targetPort`、`bandwidth` 可写入 Graph 和 Patch，原生 XML 保留对应语义标记。业务端口文本与 `exitX`、`exitY`、`entryX`、`entryY` 等几何锚点独立。
- Graph `geometry` 和 `waypoints` 使用画布绝对坐标。Studio 将 draw.io 子 cell 与折点按父坐标系换算。明确固定的位置和原始折点以保存图纸为准。
- 同一水平基线用 `align`、`axis=y`、`mode=center`。 `sameRank` 随绘图方向，`order` 的 `axis=x` 始终从左到右。 `relativePosition` 的上下左右是绝对方向。位置比较容差为 1 px，精确坐标比对容差为 0.01 px。
- `layout.templateId` 可选 `network-hierarchy`、`fanout`、`radial`、`dual-core`、`three-sites`、`iptv`。星形可提供 `centerNodeId`。原三机房模板使用既有 28 个设备和 5 个分区的 ID 槽位。模板或坐标不能满足硬约束时返回 `LAYOUT_CONFLICT`。[模板范围](../CURRENT_STATUS.md)
- `parse` 返回 Graph 草稿、核对状态和布局计划。明确数量通常逐台表示。明确要求聚合时可保留 `properties.quantity` 与 `displayMode=aggregate`。未确定的配对、关系或约束通过警告交给用户。 `LLM_DRAFT_RECOVERED` 表示根据可验证原文恢复草稿。
- `style.shapeId` 指定官方或个人素材，`style.iconHint` 请求核对官方图标标题。每条直线可指定 `style.edgeStyle=none`，并保留 Graph 的关系类型与方向。标题由原生页名管理，Telecom 业务图同时存在数据与控制流时显示图例。
- `GraphPatch` 允许节点、边、组三类增删改，以及 `update_layout`、`update_theme`。图纸级操作以当前 `diagramId` 为 ID。先预演所有操作并核查连通、业务边方向、锁定位置与授权范围。危险的删除和重接线按确认合同处理。

[网络示例](../fixtures/network.graph.json) · [业务示例](../fixtures/business.graph.json) · [API 与版本](04_API_AND_STORAGE.md)
