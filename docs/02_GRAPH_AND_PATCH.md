# 图模型、语义与 Patch

字段以 [GraphDocument Schema](../contracts/graph.schema.json) 和 [GraphPatch Schema](../contracts/patch.schema.json) 为准。Python 模型和 [Renderer 校验](../renderer/src/validate.ts) 维护各自的运行边界。修改契约时同步检查 Python、TypeScript 与 fixtures。

## 图模型

- 输入兼容 1.0 和 1.1，新快照使用 1.1。当前图类型为 `network_topology` 与 `business_architecture`。实际输入示例见 [网络](../fixtures/network.graph.json) 和 [业务](../fixtures/business.graph.json)。
- 节点、组、边的 ID 全局唯一。边连接存在的节点。组引用明确且无环，包含关系通过 `groupId` / `parentId` 表达。重命名仅改标签。
- `physical` 描述物理连接，方向为 `undirected`。依赖、调用、数据流和控制流使用对应关系，主题只改变呈现层。网络层级和 ELK 排版不能用来推断物理事实。
- 节点可保存子类型、角色、样式素材、绝对几何和锁定状态。布局算法、方向和结构化约束的枚举以 Schema 为准，冲突返回 `LAYOUT_CONFLICT`。[几何与图形映射](03_DRAWIO_ADAPTER.md)

## LLM 与原文复核

`parse_graph` 返回草稿，不创建版本。`propose_patch` 以当前 Graph 和版本为基线，返回增量操作。两条路径都有限次校验、修复与拒绝。供应商拒绝结构化响应格式时走兼容请求，后端继续做结构与语义校验。

已明示的设备数量可以展开。关系或配对缺乏依据时标记待确认，前端文本生成路径检查相关警告。显式 Graph JSON 入口允许提交调用者已确认的图。远程适配器只对能复核的明确计数拓扑启用规则恢复，返回 `LLM_DRAFT_RECOVERED` 供核对。涉及真实内部数据按 [数据决策](../DECISIONS.md#数据与部署) 执行。[适配器](../backend/app/llm/adapter.py) · [原文复核](../backend/app/llm/draft_review.py) · [回归](../backend/tests/test_counted_topology.py)

## Patch 事务

节点、边、组三类各可增、改、删。加上 `update_layout` 和 `update_theme` 共 11 个操作。两个图纸级操作以当前 `diagramId` 为操作 ID。后端按操作目标验证 `value` 和 `changes`，在内存副本统一校验，预览影响范围后确认提交。

删除关联对象和重接线遵守破坏性操作确认规则。样式与布局各有可选的任务范围约束。布局范围保留手工锁定。REST 的 `intent`、确认令牌及版本细节见 [API 与存储](04_API_AND_STORAGE.md)。[实现](../backend/app/graph/patch.py) · [Patch 入口](../backend/app/api/patches.py)
