# IMPLEMENTATION_REPORT — Phase 0

> 状态：**Phase 0 自动化部分已完成并通过测试；Windows draw.io Desktop 人工闸门 = BLOCKED（等待用户验证）**。
> 报告日期：2026-11-21。实现环境：macOS (darwin 27.2.0, arm64)、Node v22.22.1、Python 3.9.6。
> 未在本机执行的能力一律标注"未验证"，没有"已通过"的虚构记录。

## 1. 本阶段实现范围

Phase 0 目标（docs/05）：**无 LLM、无 Web、无 GPU** 的确定性路径 `Graph JSON → 语义校验 → ELK.js 布局 → .drawio 原生 XML`。

| 任务项 | 状态 | 说明 |
|---|---|---|
| 0.1 目录初始化（backend/renderer/frontend/deploy/scripts） | ✅ 完成 | frontend 仅占位说明，Phase 1 实现 |
| 0.1 运行版本与锁定依赖 | ✅ 完成 | Node ≥20（实测 v22.22.1）；Python ≥3.9（实测 3.9.6）；依赖精确版本锁定 |
| 0.1 `.env.example` 与 mock 配置 | ✅ 完成 | `deploy/env.example`，Phase 0 无需 LLM 配置 |
| 0.1 `python scripts/validate_fixtures.py` 执行记录 | ✅ 完成 | 见 §3.4 |
| 0.2 Pydantic 图模型（对应 graph.schema.json） | ✅ 完成 | `backend/app/schemas/graph.py` |
| 0.2 语义校验（全局 ID 唯一、端点存在、组有效/无环、物理线方向） | ✅ 完成 | `backend/app/graph/validate.py` + renderer 侧同规则实现 |
| 0.2 非法 Graph 明确错误码、不生成图纸 | ✅ 完成 | CLI 校验失败退出码 1 且不写输出文件（有测试） |
| 0.3 Renderer CLI 对任意合法 Graph JSON 工作 | ✅ 完成 | 无 fixture 硬编码；合成 100 节点图、嵌套组测试均走同一管线 |
| 0.3 网络拓扑布局（层级 + 正交 + 标签空间） | ✅ 完成（外观待 Desktop 人工确认） | ELK layered DOWN + 正交路由；尺寸由标签估算或保留传入尺寸 |
| 0.3 业务架构布局（容器分组 + 跨组连线） | ✅ 完成（外观待 Desktop 人工确认） | swimlane 组容器 + ELK INCLUDE_CHILDREN 层级布局 |
| 0.3 嵌套组绝对/相对坐标转换 | ✅ 完成 | 绝对→相对导出、相对→绝对回读，往返误差 ≤1px 有自动化测试 |
| 0.3 稳定 ID、真实顶点/边/组、正确父子与端点引用 | ✅ 完成 | `n_/g_/e_` 映射；引用完整性有测试 |
| 0.3 XML escaping / 中文 / 样式回归测试 | ✅ 完成 | `& < > "` + 中文标签往返测试 |
| **Phase 0 闸门：两份 fixture 经自研 renderer 生成 out/*.drawio** | ✅ 完成 | 见 §3.1，产物已提交 |
| **Phase 0 闸门：Windows draw.io Desktop 手工实测** | ⛔ **BLOCKED** | 本机为 macOS；等待用户按 §5 步骤执行 |
| **Phase 0 闸门：IMPLEMENTATION_REPORT.md** | ✅ 本文档 | |

## 2. 交付物与目录

```text
backend/
  pyproject.toml                  # pytest 配置（pythonpath/testpaths），依赖声明 pydantic>=2.7,<3
  app/schemas/graph.py            # GraphDocument v1 Pydantic 模型（extra=forbid，与 contracts 同构）
  app/graph/errors.py             # 错误码 + ValidationIssue + GraphValidationError
  app/graph/validate.py           # 跨对象语义校验（收集全部错误，不短路）
  tests/test_schema_models.py     # G-01 + 结构违规
  tests/test_semantic_validation.py  # G-02~G-05 + 物理方向警告
  tests/test_render_output.py     # X-01/X-02（ElementTree 标准解析器复验 out/*.drawio）
renderer/
  package.json / tsconfig.json    # 精确锁定：elkjs 0.12.1、fast-xml-parser 5.12.1、typescript 5.9.3、@types/node 22.20.5
  src/types.ts                    # schema 镜像类型 + n_/g_/e_ cell id 函数
  src/validate.ts                 # renderer 侧 schema+语义校验（与 Python 错误码一致）
  src/shapes/styles.ts            # kind→draw.io 样式（内置可移植形状）、边方向箭头规则、标签尺寸估算
  src/layout/elkLayout.ts         # ELK layered（含嵌套组）→ 绝对坐标；manual 模式
  src/drawio/xmlWriter.ts         # 未压缩单页 mxfile 序列化（组内相对坐标转换）
  src/drawio/xmlReader.ts         # Phase 0 只读校验/往返测试用解析器（压缩页/多页显式拒绝）
  src/cli.ts                      # generate / validate 命令，退出码 0/1/2
  test/*.test.ts                  # 30 个测试（结构、转义、往返、CLI、性能）
out/network.drawio                # 交付物：network.graph.json 生成
out/business.drawio               # 交付物：business.graph.json 生成
deploy/env.example                # Phase 1 配置预留（LLM_*、RENDERER_*、存储路径）
frontend/README.md                # Phase 1 占位
```

## 3. 实际执行的命令与结果

### 3.1 生成两张交付图（自研 renderer，无 fixture 硬编码）

```bash
cd renderer && npm run generate:all
```

实际输出：

```text
OK generated ../out/network.drawio (diagram "示例：核心交换机与三台服务器"): 7 cells, 5 edges, page 900x645, 55ms
OK generated ../out/business.drawio (diagram "示例：业务平台分区架构"): 8 cells, 4 edges, page 900x600, 60ms
```

```bash
cd renderer && npm run validate:network && npm run validate:business
```

```text
OK ../out/network.drawio: 14 cells (7 vertices incl. 1 groups, 5 edges), page 900x645, name "示例：核心交换机与三台服务器"
OK ../out/business.drawio: 14 cells (8 vertices incl. 3 groups, 4 edges), page 900x600, name "示例：业务平台分区架构"
```

生成内容要点：层级自上而下（外部网络→防火墙→核心交换机→服务器区）；服务器为 swimlane 组内子对象（相对坐标）；物理连线 `endArrow=none` 无方向箭头；跨组边由 ELK 生成正交弯点写入 `<Array as="points">`。

交付物 SHA-256（生成时刻，供 Windows 侧传输后比对）：

```text
e678318d0a1559c79cb846c6857a70d233a8533ea4487de017f960931a5878fd  out/network.drawio
d9e4be24dc54679cecec78eda0d9f901712ff1701e181d03521607e23e494caf  out/business.drawio
```

### 3.2 renderer 测试（node:test）

```bash
cd renderer && npm test
```

```text
# tests 30  # pass 30  # fail 0  # skipped 0
```

覆盖：G-02~G-05 错误码（TS 侧）、X-01 XML 可解析、X-02 vertex/edge 标志与引用完整性、X-03 中文与 `& < > "` 转义往返、X-04 嵌套组三层坐标往返 ≤1px（layered 与 manual 两种模式）、X-05 性能、CLI 集成（非法输入退出码 1 且不写文件、用法错误退出码 2）。

### 3.3 backend 测试（pytest）

```bash
cd backend && python3 -m pytest
```

```text
24 passed in 0.07s
```

覆盖：G-01（fixtures 对 `contracts/graph.schema.json` 的 Draft 2020-12 校验 + Pydantic 解析）、G-02 全局重复 ID（同类与跨类型）、G-03 端点不存在、G-04 groupId/parentId 不存在、G-05 组环/自环、物理方向警告、结构违规（版本号、ID 正则、空标签、未知 kind、非正 geometry、多余字段）、X-01/X-02（用标准库 ElementTree 复验 out/ 交付物，含组相对坐标断言）。

### 3.4 交付包素材自检（开发前验证）

```bash
python3 scripts/validate_fixtures.py
```

```text
PASS graph: network.graph.json: 6 nodes, 5 edges
PASS graph: business.graph.json: 5 nodes, 4 edges
PASS drawio XML: network.drawio: 14 cells
NOTE: Windows draw.io Desktop open/edit/save test still required.
```

> 注意：`scripts/verify_package.py` 校验的是**原始交付 ZIP 的文件清单与 SHA-256**。开发新增 backend/、renderer/、out/ 等目录后，该脚本按设计将不再通过（文件清单必然变化），不影响 `validate_fixtures.py`。这是预期行为，不是缺陷。

### 3.5 X-05 性能实测（100 节点 / 150 边，5 组，网络拓扑，DOWN 正交）

```text
# PERF X-05: layout=250.8ms serialize=0.6ms total=251ms (100 nodes / 150 edges, page 1434x9224)
```

单机实测值（macOS arm64, Node v22.22.1），未做内存采样；该合成图分层极深（每组 20 节点纵向链），页面高度偏大属正常。**未验证项**：更大规模（≥300 节点）、内存峰值、并发渲染。

## 4. 实现决策记录（需要用户知晓）

| # | 决策 | 原因与影响 |
|---|---|---|
| D-P0-1 | `layout.algorithm=layered` 时 **ELK 决定全部位置**；传入 geometry 只取 width/height 作为固定尺寸，x/y 不参与布局 | 符合 AGENTS/D-04"首次布局用 ELK.js"；fixture 的预设坐标是手绘参考，不是布局真值。`algorithm=manual` 时传入的绝对坐标原样保留（有测试） |
| D-P0-2 | 物理边（kind=physical）无论 direction 如何，渲染一律无箭头；direction≠undirected 时返回 `GRAPH_PHYSICAL_EDGE_DIRECTION` **警告** | 对 docs/02"物理连线默认不代表数据方向"与 docs/05 0.2"物理线不含默认方向约束"的实现解释：渲染层强制无方向 + 校验层告警。若需要硬错误可一行改动 |
| D-P0-3 | 单撇号 `'` 在 XML 属性中不转义（属性一律双引号包裹），`& < > "` 转义 | 与 draw.io 自身序列化行为一致；XML 规范中单引号在双引号属性内合法 |
| D-P0-4 | Edge cell 一律 `parent="1"`（根层），waypoints 用绝对坐标 | 与 fixtures/network.drawio 预制样例一致；draw.io 对父层为根的边用绝对坐标空间 |
| D-P0-5 | 画布归一化仅用于 layered 模式（内容左上角对齐 40px 边距）；manual 模式不平移 | 手工坐标必须逐像素保留（docs/03 §6） |
| D-P0-6 | Phase 0 用普通 `mxCell` 承载对象（不写 `UserObject`/object 包装）；properties（如 IP）暂不写入 XML 可见属性 | 预制样例即此形态，Desktop 兼容风险最低；Phase 2 导入器必须同时识别两种包装（docs/03 §4），届时再决定是否为属性增加 UserObject |
| D-P0-7 | renderer 内部重复实现校验（与 Python 同规则同错误码） | docs/01 架构中 renderer 接收"受校验数据"，但 CLI 独立运行时必须自防御；两侧一致性由相同错误码测试保障。代价：双份实现需同步维护，已在此记录 |
| D-P0-8 | `renderer validate` 遇到多页/压缩页直接报 `DRAWIO_UNSUPPORTED_CONTENT` | V1 范围（docs/03 §3）只生成未压缩单页；显式拒绝优于静默容错，Phase 2 放开 |
| D-P0-9 | 未指定的 `sourcePort/targetPort` 不生成端口锚点 | 不编造物理接口（D-09）；属性文本亦不渲染在图上，避免泄密与噪声 |

## 5. 需要 Windows 用户手工验证的操作步骤（Phase 0 闸门）

**以下步骤尚未执行，Phase 0 人工闸门状态 = BLOCKED。** 请在 Windows 机器上按序执行并回填 §6 模板。

1. 把本目录同步到 Windows 机器（或仅拷贝 `out/network.drawio`、`out/business.drawio` 两个文件）。
2. 安装/打开 **draw.io Desktop**（记录其版本号），分别打开两张文件。
   - [ ] network.drawio：云/防火墙/核心交换机/服务器区各对象**可单独选中、拖动**；物理线无箭头。
   - [ ] business.drawio：三个 swimlane 分区可整体拖动，组内节点可拖动，数据库为圆柱形；跨组连线带箭头（接口调用=虚线，内容读写=双向）。
3. 在 network.drawio 中：改一个节点名称 → 拖到新坐标 → 改一条边的端点 → 保存。
4. 在 business.drawio 中：拖动分组容器 → 修改一个跨组连线的端点 → 保存。
5. 检查保存后的文件仍能再次正常打开（无对象丢失、无样式丢失）。
6. 记录 Windows 版本、Desktop 版本、两个文件的 SHA-256、异常现象与截图。

> 若第 3~5 步全部正常，Phase 0 人工闸门即可标记 PASS，方可进入 Phase 1（FastAPI + 版本存储 + 最小 Web 台）。

### 手工验收记录模板（回填处）

```text
验收时间：
Windows 系统版本：
draw.io Desktop 版本：
测试文件：out/network.drawio / out/business.drawio
文件 SHA-256：
  network.drawio:
  business.drawio:
生成命令：cd renderer && npm run generate:all（Node v22.22.1, elkjs 0.12.1）
测试项：打开 / 拖动 / 重命名 / 改线 / 保存 / 重新打开
结果：BLOCKED（等待 Windows Desktop 手工验证）
观察与错误：
是否丢失节点、样式、连接：
验收人：
```

## 6. 已知限制与风险（诚实清单）

1. **Desktop 兼容性未验证**：本机无 Windows draw.io Desktop，所有"可编辑性"结论仅基于 XML 结构正确性、预制样例形态一致性（同一 mxfile/mxGraphModel/swimlane/正交边结构）与 docs 参考格式，不构成 Desktop 实测通过。
2. **ELK 正交路由不保证无交叉**：密集拓扑（尤其跨组多边）可能出现线路交叉或绕行，人工精修属预期工作流（docs/03 §1 明示）。
3. **组标题超长可能溢出 swimlane 标题栏**：ELK 按子节点内容定组宽，长标题（>组宽）会被截断显示；Phase 0 未做标题宽度补偿。
4. **尺寸估算是启发式**：无 geometry 的节点按 CJK/ASCII 宽度估算，极长标签会在 max 340px 处截断换行；带 geometry 的节点尺寸原样保留。
5. **双份校验实现**（Python/TS）需同步维护；当前由相同错误码的测试对齐。
6. **verify_package.py 按设计失效**（见 §3.4），后续阶段如需包完整性自检应另建基于新清单的脚本。
7. X-05 未记录内存占用；X-04 的 ≤1px 实际做到 0px（纯浮点换算），1px 为容差上限。

## 7. 遗留问题 / 下一阶段入口

- Phase 1（等待 Windows 闸门反馈后开始）：FastAPI（/api/v1 全套）、SQLite+文件版本快照、最小 React 台、LLM adapter（mock + OpenAI-compatible）、A-01~A-03/V-01~V-03 测试。
- Phase 2 入口依赖本阶段产物：`out/*.drawio` 的结构、cell id 映射（n_/g_/e_）与未压缩格式即回导解析器的输入契约。
- 建议改进（不阻塞）：把 `renderer validate` 升级为可校验"任意系统生成文件"（含 manifest 对比）；为 ELK 增加 `elk.layered.considerModelOrder` 调参以减少边交叉。

## 8. Phase 0.5：专业设备图标支持（2026-11-21 追加交付）

> 状态：**自动化测试全部通过 + 渲染复现已完成；Windows Desktop 人工闸门仍为 BLOCKED（与 Phase 0 闸门一并验证）**。
> 未重构 Phase 0 架构：Graph JSON、ELK.js 布局管线与 XML 序列化结构不变，Icon Registry 为纯增量模块。

### 8.1 实现内容

| 要求 | 实现 |
|---|---|
| Icon Registry | `renderer/src/shapes/iconRegistry.ts`：NodeKind → 图标描述（stencil 样式 / 兜底样式 / 默认尺寸 / 来源） |
| 优先原生形状与专业 stencil | 8 类设备全部映射到 draw.io 内置 `mxgraph.networks` stencil（Desktop 自带，无外链），`service` 用核心库 `shape=process`，`generic` 用中性平面设备盒 |
| 自定义 SVG、零在线加载 | 本地目录 `renderer/assets/icons/<名称>.svg`（kind 或 deviceType 别名）或节点级 `style.icon`；内嵌为 style 中的 data URI，无任何运行时网络请求；≤64KB、拒绝 `<script>`/`javascript:` |
| 布局考虑图标尺寸/设备名称/端口 | ELK 节点盒 = 图标盒 + 24px 标签带（标签画在图标下方 `verticalLabelPosition=bottom`）；无 geometry 时按 registry 默认尺寸并按设备名宽度加宽；连线按布局几何计算**固定方向锚点**（exitX/exitY/entryX/entryY，指向目标一侧），连接端点显式可控；Graph JSON 中的 sourcePort/targetPort 仍不映射为固定坐标（不编造端口，见 §4 D-P0-9） |
| 无法识别设备类型 | kind=`generic` → 通用设备盒图标；`properties.deviceType` 原值保留在 style 中（`aiDeviceType=<原值>`），同时每个节点写入 `aiKind=<kind>`，便于 Desktop 样式面板查看与 Phase 2 差异识别；deviceType 若恰与 registry 键同名则升级为对应专业图标 |
| 不重构 | Graph JSON schema 零改动；ELK 管线只换尺寸来源函数；XML 结构（mxfile/mxGraphModel/swimlane 组/边 parent=1）不变 |

### 8.2 Stencil 名称的权威验证（不凭记忆）

形状标识符取自 drawio v24.7.17 源码（jsdelivr CDN 可达，GitHub 直连超时）：

- `stencils/networks.xml`（57 个形状）含 "Switch"、"Router"、"Firewall"、"Server"、"Virtual Server"、"Storage"、"Cloud"、"Terminal" 等；
- `mxStencilRegistry.parseStencilSet`（viewer.min.js）：注册名 = `packageName + "." + name.toLowerCase().replace(/ /g, "_")`；
- 最终映射：switch→`mxgraph.networks.switch`、router→`.router`、firewall→`.firewall`、server→`.server`、vm→`.virtual_server`（备选 Virtual PC，选 Virtual Server 因其更贴近主机虚拟化）、database→`.storage`、cloud→`.cloud`、client→`.terminal`。

### 8.3 渲染复现与一个关键根因修复

用在线 viewer.diagrams.net（纯客户端渲染，内容为虚构样例）对生成文件做了可视化复现：

1. `mxgraph.networks` stencil 全部正确渲染：云朵、砖墙火焰防火墙、交换机机箱、机架服务器；标签在图标下方；组与正交连线正常。
2. **发现并修复**：自定义 SVG 以 base64 data URI 嵌入时图标**空白**。根因（有源码证据）：draw.io 的 style 字符串解析按 `;` 切分（`mxGraph.getCellStyle`），`...;base64,xxx` 中的分号把样式值截断为 `data:image/svg+xml`（复现：渲染出的 `<image>` href 恰为 18 字符）。修复：`svgImageStyle` 改用 draw.io 自家图片管线偏好的**百分号编码**形式 `data:image/svg+xml,%3Csvg...`（不含 `;`，`postProcessCellStyle` 有对应分支）；`node.style.icon` 的 base64 输入会被规范化为该形式。复现修复后打印机 SVG 图标正常渲染。
3. 防御性收紧：`svgImageStyle` 现在拒绝 base64/非 SVG 的 image 值并给出解释性错误。

### 8.4 实际执行的测试

```bash
cd renderer && npm test          # 45/45 通过（较 Phase 0 新增 15 个 iconRegistry 测试）
cd backend && python3 -m pytest  # 24/24 通过（对重新生成的 out/*.drawio 复验）
npm run generate:all             # 两张交付图以专业图标重新生成
```

新增测试覆盖：registry 全 kind 覆盖与尺寸正值；8 类 stencil 标识符与权威名称一致；sanitize 规则（保留中文设备名）；generic+deviceType 保留原类型；deviceType 别名升级图标；自定义 SVG 目录加载/内嵌（断言 `data:image/svg+xml,` 形式且**不含 `;base64,`**）；恶意 SVG（script/javascript:/非 SVG/超 64KB）拒绝；标签带预留（layered 下几何高度=图标高度）；生成的 XML 含 aiKind/aiDeviceType/固定锚点且可回读。

### 8.5 交付物（已更新，SHA-256 覆盖 §3.1 旧值）

```text
7e6031f886595535015912e99989bbe2c6e28e9dcec98dcf475e584f75fbb9e2  out/network.drawio
5980068c5c7cec317e8a31167987e1ca0f106d3f07949113bccd09f1fe8b0e2c  out/business.drawio
```

### 8.6 决策记录（Phase 0.5 追加）

| # | 决策 | 说明 |
|---|---|---|
| D-P05-1 | 自定义 SVG 嵌入统一为百分号编码 data URI | §8.3 根因；base64 形式会被 style 解析截断 |
| D-P05-2 | 所有节点标签画在图标下方，ELK 高度加 24px 标签带 | 统一美学与布局预留；标签带不写入 XML 几何（仅布局内部） |
| D-P05-3 | 边使用固定方向锚点（按布局几何推导），不再完全浮动 | 满足"考虑连接端口"且首版路由更可预期；Phase 2 如需用户级端口映射另行设计 |
| D-P05-4 | `aiKind`/`aiDeviceType` 写入 style 字符串 | 保留原始设备类型信息、辅助 Phase 2 差异；为自管命名空间，值经 sanitize（`;=` 与控制符替换） |
| D-P05-5 | vm 映射 `virtual_server` 而非 `virtual_pc` | 语义接近服务器虚拟化；可在 registry 一行调整 |

### 8.7 Windows 手工验收增补项（并入 §5 步骤执行）

- [ ] network.drawio：云=云朵、防火墙=砖墙火焰、核心交换机=机箱面板、三台服务器=机架服务器图标；图标可**拖动/缩放**（Ctrl+滚轮或右键编辑尺寸）；连线仍正确吸附图标轮廓。
- [ ] business.drawio：数据库=存储阵列图标、终端=终端设备图标、服务=流程框；组容器拖动时组内图标随动。
- [ ] 任一节点 Edit Style 中可见 `aiKind=...`（generic 节点还有 `aiDeviceType=...`）。
- [ ] 修改图标尺寸后保存再打开，形状不变形、标签不丢。

## 9. Phase 1：完整首次生成工作流（2026-11-21 交付）

> 状态：**后端 API、版本存储、LLM 适配、最小 Web 工作台均已实现并通过自动化测试；docker compose 未在本机验证（无 Docker）**。
> 按用户指示越过"Windows Desktop 人工闸门"继续开发；该闸门仍为 BLOCKED，Phase 1 产物在 Desktop 中的可编辑性沿未验证状态记录。

### 9.1 实现内容（对照 docs/05 Phase 1 任务清单）

| 任务 | 实现 |
|---|---|
| FastAPI（创建/查询/校验/布局/导出/版本列表） | `backend/app/api/diagrams.py`：`POST /api/v1/diagrams`、`GET /api/v1/diagrams/{id}`、`POST /api/v1/diagrams/parse`、`POST .../validate`、`POST .../layout`、`GET .../export/drawio?version=N`、`GET .../versions`、`GET /api/v1/health`；响应封套 `{requestId, data}` / `{requestId, error{code,message,details}}`；`/api/docs` 提供 OpenAPI |
| SQLite + 文件版本快照 | `app/storage/db.py`（projects/diagrams/diagram_versions/ai_jobs 四表）+ `app/storage/versions.py`（`storage/diagrams/<id>/vNNNN/{graph.json, diagram.drawio, manifest.json, patch.json}`，SHA-256，原子 rename 发布，DB 失败回滚目录（V-03），`baseVersion` 乐观锁冲突返回 `VERSION_CONFLICT` 409） |
| 渲染子进程桥接 | `app/services/renderer.py`：argv 数组 + `shell=False` + timeout + 输出大小上限；renderer 的 `ERROR <CODE>` stderr 协议映射为 API 错误码 |
| 最小 React 管理台 | `frontend/`（React 18 + TS + Vite）：生成图纸 / 文本解析 / 校验 Graph / 图纸与版本（列表、版本历史、SHA-256、逐版本下载、基于当前版本重排）。无画布 |
| LLM adapter | `app/llm/adapter.py`：`MockLlmAdapter`（确定性规则解析，动词感知的边类型：读写→dataflow 双向 / 调用→logical 正向 / 设备连接→physical 无向；数量词展开；IP 片段显式不解析并告警）+ `OpenAICompatibleAdapter`（/chat/completions、JSON 约束提示词、Pydantic 校验、最多 LLM_MAX_RETRIES 次修复反馈，超限 `LLM_INVALID_OUTPUT`）；`LLM_ENABLED=false` 时 JSON 路径完整可用（A-01） |
| 不制造事实 | mock 解析器不虚构连接/IP/端口：无端点子句→`AMBIGUOUS_RELATION`（requiresConfirmation=true）且不建边；未知设备→generic+deviceType+`DEVICE_TYPE_GUESSED`；含 IP→`IP_ADDRESSES_NOT_PARSED` |

### 9.2 实际执行的命令与结果

```bash
cd backend && python3 -m pytest         # 55 passed（24 Phase 0/0.5 + 14 Phase 1 API + 17 文本用例）
cd frontend && npm install && npm run build   # 构建成功（151.63 kB JS / 2.21 kB CSS）
cd renderer && npm test                 # 45/45（未受 Phase 1 影响）
python3 -m uvicorn app.main:app ...     # 浏览器端到端冒烟：生成 v1 + 下载 + mock 文本解析（截图见对话记录）
```

Phase 1 闸门"至少 10 个文本用例可生成合法 Graph"：`tests/test_phase1_text_cases.py` 覆盖 12 个正向用例 + 5 个真实错误/边界用例（无设备文本、自环、未知设备、歧义子句、ID 派生），全部通过并作为归档。

### 9.3 端到端冒烟（真实执行）

`LLM_ENABLED=true LLM_PROVIDER=mock uvicorn app.main:app` 启动后浏览器操作：
1. 生成页加载"网络拓扑"示例 → 点击生成 → `已创建 demo_network … v1` + SHA-256 + 下载链接（截图确认）。
2. 文本解析页输入"一台核心交换机连接三台服务器" → 草稿 4 节点/3 边/Schema 合法（截图确认）。
3. `/health` 与 `/api/v1/health` 均报告 rendererAvailable=true、llm enabled(mock)。

### 9.4 决策记录（Phase 1 追加）

| # | 决策 | 说明 |
|---|---|---|
| D-P1-1 | 创建图纸直接接收 GraphDocument JSON（而非仅文本） | docs/04 的 parse 端点独立存在；JSON 直达路径即 D-07 确定性路径 |
| D-P1-2 | `POST /diagrams/{id}/layout` 以新版本落盘（origin=layout）而非仅返回预览 | Phase 1 无局部修改，整图重排 = 新版本；`baseVersion` 必填并做 409 检查 |
| D-P1-3 | ai_jobs 只记录请求元数据（类型/提供商/状态/耗时/错误码），不记录原文与拓扑 | docs/04 §6 日志红线 |
| D-P1-4 | mock 解析器的边类型按动词区分（读写=数据流双向、调用=逻辑正向、连接=物理无向） | 确定性可测试；真实模型接入后由提示词约束（`llm/prompts.py`） |
| D-P1-5 | `documentWarnings` 与校验器警告在 API 分列返回 | LLM 产生的 warning（歧义/未知设备/IP）与语义校验警告来源不同，前端分别着色 |
| D-P1-6 | compose/Dockerfile 已编写但未在本机执行 | 本机无 Docker；启动命令、卷挂载与构建步骤经人工核对，标记"未验证"，见 §9.5 |

### 9.5 Phase 1 已知限制

1. **docker compose up --build 未实际执行**（本机无 Docker）；`deploy/Dockerfile`（node:20-bookworm-slim + python3）与 `deploy/compose.yaml` 仅为交付物。
2. 文本解析质量为 mock 基线：复杂句式/嵌套分区不做承诺（docs/06 §5 的语义质量评估属后续基准工作）。
3. 前端"重新布局"在并发修改下可能返回 409（乐观锁按设计生效，UI 提示错误码）。
4. LLM 兼容端点的 `response_format=json_object` 依赖服务商支持；不支持时由 JSON 提取兜底 + 有限重试。

## 10. Phase 2：Desktop 回导与 AI 增量修改（2026-11-21 交付）

> 状态：**安全导入器、Diff、GraphPatch 引擎、预览/确认/原子应用、XML 定向编辑、前端两个新页签均已实现并通过自动化测试**；真实 Windows Desktop 上传回导仍属 BLOCKED 人工闸门（本阶段用"模拟桌面修改的 XML"完成自动化与 API 级验证）。

### 10.1 实现内容（对照 docs/05 Phase 2 任务清单）

| 任务 | 实现 |
|---|---|
| 2.1 安全解析未压缩与压缩页 | `app/importer/xml_parser.py`：压缩页按 drawio v24.7.17 `Graph.compress/decompress` 源码确认的管线解码（`encodeURIComponent(xml) → deflateRaw → base64`，Python 侧 `quote(safe="!~*'()") + zlib(wbits=-15) + b64`）；**解压后大小上限 6MB（流式解压防炸弹）**；上传 ≤10MB；DOCTYPE/ENTITY 一律拒绝；多页文件 → `DRAWIO_UNSUPPORTED_CONTENT`（415），原文件不动 |
| 2.1 识别 mxCell/object/UserObject 等 | `object`/`UserObject` 包装：外层 id/label + 内层 mxCell 合并解析；`aiKind`/`aiDeviceType` 样式键反推设备类型；未知 cell（无 n_/g_/e_ 前缀且无 aiKind）收集为 unknown 列表，**原样保留不删除不转换** |
| 2.1 差异预览 | `model_map.diff_graphs`：节点增删/改名/移动/类型变化，边增删/重接/标签变化，组增删/改名，附 summary 计数 |
| 2.1 baseVersion + preview→commit | `POST /import/drawio`（multipart+baseVersion）→ 一次性 confirmationToken（内存 TTL 15min）；`POST /import/commit` 重新核对当前版本后提交；**提交时上传的 XML 原样存储**（XML=图形事实源），派生 graph 为语义视图；语义-only 字段（properties/origin/manualLocked）从当前版本为存活节点保留（桌面改名/移动不会丢 IP 标注） |
| 2.2 Patch 9 种操作 | `app/graph/patch.py`：先经 `contracts/patch.schema.json`（jsonschema Draft 2020-12）校验，再逐操作语义校验；add/update/remove × node/edge/group；全部操作先应用到内存副本并整体校验，失败不产生半成品 |
| 2.2 破坏性确认 | remove_node 有关联边 → 需 `requiresConfirmation` 或 `cascade`；remove_edge/update_edge 改端点/类型 → 需 `requiresConfirmation`；remove_group 非空 → 需确认+cascade；缺确认 → `DESTRUCTIVE_CHANGE_CONFIRMATION_REQUIRED`（422） |
| 2.2 位置保护 | `manualLocked` 对象的 geometry 更新 → `LAYOUT_CONFLICT`（409）；新增组内成员时：组内锚点插入，未锁定的满组向下扩容（成员不动），锁定满组 → `LAYOUT_CONFLICT`；根级节点锚点邻近插入 + 画布向下扩容；从不自动全图重排（`layoutPlan.movedNodes` 恒为空） |
| 2.2 定向 XML 修改 | `app/importer/xml_edit.py`：只改动受影响 cell（绝对→相对坐标换算走 XML 父链）；新增节点样式复用 Phase 0.5 stencil 模板 + aiKind；边按 kind/direction 生成箭头与固定锚点；未知 cell 与其他用户样式逐字节保留；graphId↔cellId 映射存入 manifest（导入重映射场景） |
| API | `POST /api/v1/diagrams/{id}/import/drawio`、`/import/commit`、`/patch/preview`、`/patch/apply`；apply 需一次性令牌 + baseVersion 双重核对，令牌预览后重放/版本推进 → 409 |
| mock propose_patch | 支持"新增N台设备并连接目标 / 删除目标 / 重命名目标为新名"；目标按 label 精确→包含匹配，命中多个或未命中 → `AMBIGUOUS_RELATION`（不虚构连接）；新增节点 id 用推断出的英文 kind 作基名（firewall_1 等） |
| 前端 | 新增"导入回导"页（选图纸→上传→差异表+警告→确认提交）与"AI 修改"页（指令→预览（确认要求/受影响对象/警告/布局计划/差异）→确认应用→下载新版本） |

### 10.2 实际执行的命令与结果

```bash
cd backend && python3 -m pytest      # 76 passed（24 Phase 0/0.5 + 31 Phase 1 + 21 Phase 2）
cd renderer && npm test              # 45/45（未受影响）
# API 级全链路（curl，真实执行）：
# v1 initial → patch preview/apply → v2 ai_patch → 模拟桌面修改 → import preview/commit → v3 desktop_import
# → 指令 patch → v4 ai_patch；版本链 [(1,initial),(2,ai_patch),(3,desktop_import),(4,ai_patch)]
# 浏览器 UI：AI 修改页 预览→应用 截图确认；重复指令正确返回 GRAPH_DUPLICATE_ID 错误面板
```

### 10.3 测试覆盖（docs/06 §3 对应）

| 编号 | 结果 | 说明 |
|---|---|---|
| I-01 | ✅ | 未压缩回读：diff=0 + 提交后 v2 graph 与 v1 一致；桌面模拟修改（改名/移动/重接）diff 正确且 XML 原样存储 |
| I-02 | ✅ | 压缩页按 drawio 管线解码（测试内用同管线构造压缩文件，断言往返） |
| I-03 | ✅ | 未知自定义 cell：警告 `UNKNOWN_CELLS_PRESERVED`；提交与后续 Patch 应用后 `custom_shape` 仍逐字存在 |
| I-04 | ✅ | 多页文件 415 拒绝，current_version 不变 |
| I-05 | ✅ | DOCTYPE/ENTITY 400 拒绝；超大上传 413；压缩炸弹（~8MB 解压）413/415 拒绝 |
| P-01 | ✅ | 新增 2 节点 2 边：旧对象几何逐项不变；XML 新 cell parent=g_server_zone、stencil 样式、aiKind；令牌一次性 |
| P-02 | ✅ | 删除有关联边节点：未确认 422；确认+cascade 后边级联移除 |
| P-03 | ✅ | 重接线未确认 422；确认后 XML target 更新 |
| P-04 | ✅ | manualLocked 节点移动 → 409 `LAYOUT_CONFLICT`；锁定满组插入 → 409；未锁满组向下扩容且成员不动 |
| P-05 | ✅ | 预览不落库；令牌在版本推进后 apply → 409；baseVersion 不符 → 409 |
| 补充 | ✅ | patch.schema.json 非法结构 400；禁改字段（kind 等）400；mock 指令目标歧义 422 |

### 10.4 决策记录（Phase 2 追加）

| # | 决策 | 说明 |
|---|---|---|
| D-P2-1 | 提交回导时**上传 XML 原样入库**，派生 graph 仅作语义视图 | docs/02 §8：XML 是图形事实源；确保未知对象与用户样式零损耗 |
| D-P2-2 | 语义-only 字段（properties/origin/manualLocked）跨桌面回导保留 | XML 不承载这些字段，不做保留会导致 IP 标注等语义数据在正常桌面循环中丢失 |
| D-P2-3 | 创建/重排后用渲染输出的真实几何**回写存储 graph**（reconcile_geometry） | 否则存储 graph 保留占位坐标，回导 diff 会显示全量移动；同时保证锚点插入基于真实位置 |
| D-P2-4 | Patch 应用 = 预览重放 + 定向 XML 编辑 + 原子提交 | 预览令牌一次性消费；apply 时对当前版本重新跑 preview，杜绝"预览后图已变"的陈旧应用 |
| D-P2-5 | 根级无空位时允许画布向下扩容，锁定满组才 LAYOUT_CONFLICT | docs/03 §6 允许"扩容画布/组（需保留相关对象）"；冲突语义收敛到"无法不动锁定对象" |
| D-P2-6 | Python 侧节点/边样式模板与 TS iconRegistry 重复一份 | 定向编辑不经过 ELK 渲染器；两份模板同为 mxgraph.networks 权威映射，报告中声明同步义务（与 D-P0-7 同类） |
| D-P2-7 | 预览令牌存内存（TTL 15min、一次性） | 单进程 MVP；多实例部署需改外部存储，已在限制中记录 |

### 10.5 Phase 2 已知限制

1. **真实 Windows Desktop 上传回导未执行**（闸门 BLOCKED 继承）；自动化以模拟桌面修改的 XML 覆盖。
2. ~~压缩页 Patch 拒绝~~ 已在评审修复（§11 P0-1）中解决：导入提交时压缩页规范化为未压缩入库。导入仍不支持多页（显式拒绝）。
3. 令牌存内存：重启服务后未消费的预览令牌失效（客户端需重新预览）。
4. `renderer validate` 未接入导入流程的结构预检（导入走 Python 解析器自校验，二者规则一致但实现独立）。
5. Diff 为字段级摘要，不含样式级细粒度（style 变更未逐键对比）。

## 11. 评审修复（Phase 2.1，2026-11-22）

对项目目标与实现进行全面评审后，修复了三个 P0 级正确性缺陷（均为"语义图 ↔ 图形层"双向保真问题）。修复前后的行为对照与证据：

### 11.1 P0-1：压缩页回导后 AI 修改被永久卡死

- **原缺陷**：导入提交将上传 XML 原样入库，若 Desktop 保存出压缩页，后续所有 Patch 应用因"压缩页不支持编辑"被拒绝，用户无出路。
- **修复**：导入提交时经 `normalize_to_uncompressed`（xml_parser.py）把压缩页解码为未压缩单页入库（语义不变，仅编码规范化），manifest 记录 `normalizedFromCompressed`；commit 响应新增该字段。
- **测试**：I-02 改写——压缩回导后断言入库为未压缩，并**在其上继续完成一次 Patch 应用**（闭合卡死链路）。

### 11.2 P0-2：`update_edge` 改类型后 XML 样式不同步

- **原缺陷**：patch 允许改边的 kind/direction（语义层更新），但 XML 定向编辑不重写 style，下载图纸的箭头/虚线仍是旧类型。
- **修复**：xml_edit.py 的 update_edge 在 kind/direction 变化时按模板重建样式（含 `aiKind/aiDirection` 标记与锚点）；**仅端点变化**时只刷新 exitX/entryX 等锚点键、保留用户其余样式。
- **测试**：P-03 扩展（物理→dataflow：断言 `endArrow=block`、`strokeColor=#4A7E53`、标记更新）；新增"纯端点变更保留样式、锚点仍在"用例。

### 11.3 P0-3：边类型回导静默退化

- **原缺陷**：renderer 不在边样式上写语义标记，回导走箭头启发式，logical/control/dependency 全部退化为 dataflow，且 diff 不比较边类型 → 类型丢失既发生又不可见。
- **修复**：① renderer `composeEdgeStyle` 为每条边写入 `aiKind=<kind>;aiDirection=<direction>`；② 导入侧优先读取这两个标记（箭头启发式仅作为 Desktop 手绘边的回退，报告中声明其局限）；③ `diff_graphs` 新增 `edgeKindChanged`/`edgeDirectionChanged` 并计入 summary。
- **测试**：业务图 fixture 回导 diff=0 且四种边 kind/direction 逐项保留；"Desktop 手绘箭头（无标记）"场景的启发式回退结果以 `edgeKindChanged` 显式上报。

### 11.4 交付物与测试

`out/*.drawio` 已用修复后 renderer 重新生成（边样式新增语义标记，SHA-256 取代 §8.5 旧值）：

```text
3d25698b562f2dc996238876f722f0ec0520901e408232499e180ee9b27c394e  out/network.drawio
ee97759678844175bd499ae2d67d375ffae055480f041683bb21cbdb58d06b99  out/business.drawio
```

回归：backend **79 passed**（+3：业务往返、端点变更锚点、启发式 diff 检测）；renderer **45/45**（含新断言）；`validate_fixtures.py` PASS。

### 11.5 评审中确认、本次未修（待排期）

按优先级：上传先读后限（内存 DoS 面）→ DOCTYPE 全文扫描 → 流式下载 → 版本回滚端点 → 导入后自动锁定策略声明 → 重复实现对照测试 → frontend lockfile/npm ci → 前端自动化。详见评审记录。

## 12. P1 加固与文档体系（2026-11-23）

### 12.1 评审 P1 项修复（对照评审记录）

| 项 | 修复 | 验证 |
|---|---|---|
| 上传先读后限（内存 DoS 面） | `imports.py::_read_upload_limited`：256KB 分块流式读取，超限立即 413，不再全量缓冲 | 大文件（~100KB vs 1KB 限制）流式拒绝测试 |
| DOCTYPE 检查只扫首尾窗口 | 新增共用 `guard_no_dtd`（xml_parser.py），全文正则扫描；parse/normalize/xml_edit 三处统一接入 | DOCTYPE 藏于 5KB 注释之后 → 400 拒绝（旧窗口检查会放过） |
| 下载非流式 | export 改 `StreamingResponse`，256KB 分块读盘，保留 Content-Disposition/X-Content-SHA256 | 既有导出测试全部保持通过 |
| Dockerfile frontend 未锁依赖 | frontend 补交 package-lock.json 并改 `npm ci`；新增仓库根 `.dockerignore`；镜像/Compose 增加 HEALTHCHECK | 静态核对（无 Docker 实机，维持"未验证"声明） |
| PreviewTokenStore 清理失效 | `_ts` 缺失按 0 处理立即过期（旧默认值使差值恒 0） | 代码审查确认 |
| 版本回滚缺失（docs/04 §5.5 / docs/01 §6） | `POST /diagrams/{id}/rollback {targetVersion, baseVersion}`：创建 origin=rollback 新版本指向目标内容，历史不动；前端版本页新增"回滚到此版本" | 新端点测试：回滚成功（v3=回滚，v1 字节不变，链完整）、409 过期、404 目标不存在 |
| 重排无二次确认 | 前端"重新布局"增加 confirm 弹窗（提示手工位置丢失、可回滚） | 前端构建通过 |
| 锁定策略未声明（docs/02 §8） | 策略明示：manualLocked 为显式语义字段，跨回导保留；Desktop 移动不自动锁定，解锁是用户决定 | 新增导入保留 manualLocked 的断言测试 |
| 双实现漂移无检测 | 新增 tests/test_phase_p1.py 同步测试：静态（TS networksStencil 参数 vs Python mxgraph.networks 清单一致）+ 行为（10 种 kind 渲染→导入全保真） | 8/8 通过 |

### 12.2 文档体系

新增实现侧文档四份（需求侧 docs/00–07 保持原样）：

- [docs/08_IMPLEMENTED_ARCHITECTURE.md](docs/08_IMPLEMENTED_ARCHITECTURE.md)：实际架构、三条核心数据流、关键约定、安全机制、API 一览
- [docs/09_DEPLOYMENT.md](docs/09_DEPLOYMENT.md)：Docker 与裸机两条部署路径、环境变量表、备份/升级、已知限制
- [docs/10_VERIFICATION_MANUAL.md](docs/10_VERIFICATION_MANUAL.md)：自动化验证命令与预期输出 + Windows Desktop 人工验收清单（含压缩页专项）+ 记录模板
- [docs/11_OPEN_ISSUES.md](docs/11_OPEN_ISSUES.md)：遗留问题台账（阻塞/安全/功能/工程四类 + WONTFIX 理由）

### 12.3 回归

backend **87 passed**（79 + 8 个 P1 测试）；renderer **45/45**；`validate_fixtures.py` PASS。

### 12.4 容器部署首次实机记录（2026-11-23，用户环境）

- `docker compose up --build`：**镜像构建成功**（160.2s，前端/渲染器 npm ci + 构建均通过）
- 运行时失败：`ModuleNotFoundError: No module named 'app.storage'`
- 根因：`.dockerignore` 裸名模式 `storage` 在 Docker 的匹配规则下命中任意层级，误排除 `backend/app/storage/` 代码包
- 修复：运行时数据目录锚定为 `/storage`、`/data`、`/out`；新增 `tests/test_dockerignore_guard.py`（模拟 dockerignore 匹配语义，断言全部 backend/frontend/renderer 运行时文件不被排除、数据目录仍被排除）
- 状态：待用户重跑确认运行时（docs/09、docs/11 B-2 已同步更新）

### 12.5 容器运行时的最终根因（2026-11-23 第二次修正）

服务器 `--no-cache` 重建仍失败，追查证明 `.dockerignore` 两轮修复均在处理幻影——**真正的根因是 `.gitignore`**：裸名规则 `storage/`（无前导 `/`，同样匹配任意层级）使 `backend/app/storage/` 这个 Python 包从未进入 Git，服务器克隆出的仓库里没有该目录。修复：`.gitignore` 规则锚定（`/storage/`、`/data/`）、缺失的 `db.py`/`versions.py` 与四个缺失的 `__init__.py`（api/storage/llm/services）补交，守卫测试 `test_git_tracks_all_runtime_packages` 确保运行时包文件永远在 Git 内。backend 92 passed。

另：用户 deploy/.env 使用了相对路径 `RENDERER_CLI=./renderer/...`、`STORAGE_ROOT=./storage` 等，会在容器内覆盖镜像内置的正确绝对路径（WORKDIR=/studio/backend）——部署时该文件应只保留 `LLM_*` 与限额类变量。

## 13. 素材扩展：自定义 SVG 通道 + 设备别名表 + 组网图模板（2026-11-23）

### 13.1 交付内容

| 项 | 说明 |
|---|---|
| 自定义 SVG 默认素材 | `renderer/assets/icons/`：**项目自绘原创**蓝色渐变风格 3 枚（access_point 无线AP / vpn_gateway VPN网关 / ids_ips 入侵检测）。未采用网传素材包（CSDN 包仅限个人学习、Flaticon 需署名、Cisco 图标涉商标），通道可随时替换任意 SVG，用法见 icons/README.md |
| 设备别名表（无需改 schema） | `ALIAS_REGISTRY`（TS）+ `ALIAS_STYLES`（Python 镜像）：8 个 `properties.deviceType` 别名映射到 draw.io 内置 stencil——access_point→wireless_hub、load_balancer、modem、proxy→proxy_server、vpn_gateway→secured、hub、mainframe、rack。别名节点 patch 新增时同样获得正确 stencil |
| 组网图模板 | `fixtures/templates/enterprise_network.graph.json`（互联网→出口路由→防火墙→核心→接入/无线/服务器三分区，VPN 旁挂，链路标注）；工作台"生成图纸"页新增**组网图模板**示例按钮；产物 `out/enterprise_network.drawio`（16 顶点/12 边）已生成并经 viewer 渲染验证（PNG 见交付记录） |

### 13.2 图标解析验证（enterprise_network.drawio 实测）

VPN 网关与两台无线 AP → **内嵌自定义 SVG**（含 aiDeviceType 保留）；负载均衡 → load_balancer stencil；
云/路由/防火墙/交换机/服务器/数据库 → 基础 stencil。全部 13 节点解析路径符合优先级设计。

### 13.3 回归

renderer **48/48**（+3：别名 stencil、SVG 覆盖别名、别名渲染往返）；backend **92/92**（同步测试覆盖两侧别名表）。

### 13.4 说明

- 流程图/组织结构图仍不在支持范围（需 schema 枚举扩展，见 docs/11 F-3）；"画布拖拽调整"由 draw.io Desktop 承担（边界 D-02）
- mock 文本解析对别名设备（如中文"无线AP"）不会自动归一为英文别名——别名靠 Graph JSON 的 deviceType 显式指定

## 14. 线上缺陷修复：OpenAI 提示词构建 KeyError（2026-11-24）

用户以阿里云 MaaS qwen 通道实机调用"文本解析"时暴露：`PARSE_GRAPH_SYSTEM_PROMPT.format(schema=...)`
抛 `KeyError: 'code'`——模板中的字面 JSON 示例 `{code: "AMBIGUOUS_RELATION"...}` 被 `str.format`
当作占位符。该缺陷位于此前"未验证"的 OpenAI 真实分支（mock 测试不可见），修复为精确占位符
`replace("{schema}", ...)`（`parse_graph` 与 `propose_patch` 两个构建器同修）。

附带加固：`_chat` 对 `response_format` 参数被端点拒绝（HTTP 400）时自动去参重试一次（部分
OpenAI 兼容通道不支持该参数；JSON 提取兜底不变）。

新增 `tests/test_llm_openai.py`（6 例）：提示词括号安全渲染（本可提前拦截此 bug）、
markdown 围栏 JSON 提取、非法输出耗尽修复轮次、修复后恢复、response_format 400 回退、
5xx → LLM_UNAVAILABLE。backend **98 passed**。

## 15. 线上缺陷修复 2：LLM 幻觉字段清洗（2026-11-24）

用户 qwen 通道第二轮实测暴露：模型给**边**对象虚构 `properties` 字段（schema 的 edge 无此字段且
additionalProperties:false），3 轮修复均未纠正 → `LLM_INVALID_OUTPUT`。修复两层：

1. **提示词**：新增第 9 条"字段白名单"规则（node/edge/group/顶层各自允许的字段，明确"边没有
   properties 字段"，禁止 explanation/notes 等额外字段）；
2. **适配器兜底**：`normalize_llm_graph_draft` 在 Pydantic 校验前剔除 LLM 草稿中白名单之外的
   键（顶层与 node/edge/group 分节过滤，仅删不改，丢弃字段记入日志）——结构性错误仍走修复/拒绝
   循环；这是"模型输出不可信、后端兜底"原则在字段层的落实，不放宽存储校验。

附带：适配器每轮尝试输出**脱敏日志**（metadata only：节点/边数、失败原因摘要，不含原文与拓扑），
解决"页面一直解析中、后台无日志"的观测盲区。

新增测试 3 例（幻觉字段单测、含多余字段端到端解析、提示词白名单断言）。backend **101 passed**。

## 16. 网络拓扑布局层级 + Cisco 图标主题（2026-11-24）

用户用"一台核心交换机连接三台服务器，上联防火墙，防火墙连公网"实测后提出两点：层级顺序不对、图标风格要达到
参考图（draw.io 自带 Cisco 网络模板）的样式。两点均已实现并用官方渲染器出图验收。

### 16.1 布局：无向连线按网络层级定向

- **根因**：模型按句子语序输出连线（核心交换机→服务器、核心交换机→防火墙、防火墙→公网），ELK 自上而下把
  source 放上、target 放下，于是服务器与防火墙被排到交换机下方同一层、公网在最底。
- **本地复现**（y 越小越靠上）：核心交换机 40；服务器×3 为 204、防火墙 206（同排）；公网 404。
- **修复**：`renderer/src/layout/networkTier.ts`——网络拓扑图中 `undirected` 边在**喂给布局引擎前**按层级定向
  （云 0 → 出口路由 1 → 防火墙 2 → 交换机 3 → 服务器/数据库/终端 4），层级高者为 source。语义图与 XML 的
  source/target **完全不变**（有测试断言）；有向边保持声明方向；UP/LEFT 方向做了镜像处理。这正是 docs/03 §1
  早已写明的位置模板（位置模板不是业务事实，不补造 Edge）。
- **同层顺序**：启用 ELK `crossingMinimization.forceNodeModelOrder`，服务器 1/2/3 按输入顺序从左到右
  （原先为 3/1/2）。取舍：让出部分交叉最小化，密集图连线交叉可能略多（docs/11 Q-10）。
- **验收坐标**：公网 40 → 防火墙 241 → 核心交换机 430 → 服务器 1/2/3 同排 621（x = 40 / 165 / 290）。

### 16.2 样式：Cisco 图标主题

- **根因**：此前映射到 draw.io 内置 **Networks** 库（黑白线稿）；参考图用的是 draw.io 内置的另一套
  **Cisco** 库（`mxgraph.cisco.<分区>.<形状>`，实心蓝 `#036897` + 白色线条）。两套 Desktop 都自带，无需外部素材。
- **核实**：通过 GitHub API 取得 drawio v24.7.17 `stencils/cisco/*.xml` 的形状定义，并用官方 viewer 渲染
  60 余个候选与参考图放大比对，映射全部精确对上：

| 设备 | Cisco 形状 | 与参考图 |
|---|---|---|
| 交换机 | `misc.route_switch_processor` | 一致（库中原名 Route Switch Processor） |
| 防火墙 | `security.ios_firewall` | 一致 |
| 路由器 | `routers.router` | 一致 |
| 云 / 公网 | `storage.cloud`（白底描边、文字在云内） | 一致 |
| 服务器 | `servers.server_with_router` | 一致（用户确认选细塔造型） |
| 数据库 / 终端 / 虚拟机 | `storage.relational_database` / `computers_and_peripherals.pc` / `servers.software_based_server` | 参考图无对应，取语义最接近者 |

- **实现**：Icon Registry 新增 `cisco` 主题（`CISCO_ICON_REGISTRY` / `CISCO_ALIAS_REGISTRY`）；网络拓扑图默认
  `cisco`，业务架构图保持 `networks`；`metadata.iconTheme` 整图切换、`node.style.iconTheme` 单节点切换。
  连线为图 2 同款**细黑直线**（无正交弯点、无固定锚头；物理线无箭头；非物理线保留箭头与虚线；标签白底）。
  Python 侧 `xml_edit` 同步镜像，Patch 新增的节点/连线风格一致；导入器可从 Cisco 形状反推设备类型。
- **默认自绘 SVG** 移入 `renderer/assets/icons/examples/`（不再自动加载）：它们是 Cisco 映射不存在时的过渡素材，
  留在顶层会覆盖原生 Cisco 图标（`access_point` / `vpn_gateway`）。

### 16.3 顺带发现并修复的既有问题

| 问题 | 影响 | 修复 |
|---|---|---|
| 渲染器 TS 校验器重建文档时丢弃 `metadata`，并把 `layout` 写死为 `layered/DOWN` | 用户设置的 `direction: RIGHT/UP/LEFT`、`algorithm: manual`、`metadata.iconTheme` **一直被静默忽略** | 校验后原样透传（新增 CLI 回归测试） |
| 间距选项只设在根节点，ELK 不继承进分组容器 | 组内层间距退回默认 20（根层 80），组内堆叠设备拥挤 | 间距选项同时下发给分组（组内 44 → 104） |
| Cisco 图标标签贴住图案下沿 | 视觉重叠 | 标签 `spacingTop=8` |
| 标签被译成英文、连线出现自编标签（Connection / Uplink） | 见用户实测图 | 提示词第 10、11 条（原文语言、物理线默认无标签）+ 后端泛称标签清洗（明确命名的标签保留） |

### 16.4 回归与验收

renderer **64 passed**（+16：层级定向、同层顺序、语义不变、有向边、UP/LEFT、主题选择与覆盖、Cisco 别名回退、
CLI 透传回归）；backend **108 passed**（+7：标签清洗、提示词规则、Cisco 同步、主题覆盖、Patch 风格）。
视觉验收（官方 viewer 渲染，PNG 见交付）：原句组网图、企业组网模板、业务架构图（保持原样）。

### 16.5 未做 / 待定

- 分组容器仍是实底 swimlane，未改成参考图的虚线框（用户三点确认未涉及，列为可选项 docs/11 Q-11）
- 层级按设备类型判定：多台防火墙会排到同一层（docs/11 Q-9）

## 17. V1.2 专业图形生成升级（2026-11-25）

### 实施范围

- GraphDocument 1.1 增加主题、线路策略、六种布局约束及星形和分区策略。1.0 历史 Graph JSON 与 XML 继续原版本读取。
- 官方 Shape Catalog 包含 2,289 项原生素材及变体，12 个 Cisco Classic 素材以 draw.io v24.7.17 stencil 实际尺寸校准。Chrome 使用官方 Viewer 渲染了 12 张真实素材预览。
- TypeScript Renderer 统一生成与 Patch 的样式、图标尺寸、连线路由及检查结果。Python 应用最终语义变更后，对已存 XML 做定向修改，保留对应 cell 的人工样式与折点。
- 主题、素材、SVG 导入、历史节点提取、可往返的 `mxlibrary`、个人收藏和设备默认映射进入 FastAPI 与 React 工作台。
- 图纸质量报告与视觉状态随版本快照保存，压缩回导保留原始输入。新增显式全局和局部布局参数，保留版本冲突、未知对象及手工坐标保护。

### 验证命令

```bash
npm --prefix renderer test
.venv/bin/python -m pytest backend/tests
npm --prefix frontend run build
.venv/bin/python scripts/validate_fixtures.py
.venv/bin/python scripts/benchmark_v1_2.py
```

Renderer 71/71、FastAPI 后端 115/115。TypeScript 和 Vite 构建、Graph JSON 样例检查以及四张生成图的 XML 结构检查通过。后端测试输出一条既有 Starlette TestClient 依赖弃用提示。

Chrome 工作台实测通过文字录入、草稿、生成、质量报告、下载、中文检索、原生预览、收藏、设备默认映射、SVG 上传预览、素材导出和版本质量报告。V1.2 功能验收映射见 [验证手册](docs/10_VERIFICATION_MANUAL.md)。

### 绘图性能

Apple M4，本地 Node.js 22.22.1，使用同一树形拓扑生成器并加入一个节点。首次耗时含 CLI 启动与质量检查，局部插入为 Renderer `resolve` 独立耗时。计时项为毫秒。

| 节点 / 边 | 首次总耗时 | 素材解析 | 布局和路由 | XML 序列化 | 局部插入 |
|---|---:|---:|---:|---:|---:|
| 10 / 9 | 139.2 | 1.8 | 60.4 | 0.2 | 71.4 |
| 50 / 49 | 166.7 | 2.6 | 82.8 | 0.4 | 75.3 |
| 200 / 199 | 244.1 | 3.8 | 140.3 | 0.7 | 94.6 |
| 500 / 499 | 534.0 | 7.3 | 352.6 | 1.4 | 244.3 |
| 1000 / 999 | 965.0 | 13.4 | 625.7 | 2.2 | 412.6 |

五个样本的确定性质量检查均通过。1000 节点局部插入采用移除一个叶结点后插入，以保持契约上限。

### 真实模型验收

Ollama 0.40.11，`qwen3.5:2b`，模型摘要前缀 `0689d44085e0`。经本地 OpenAI-compatible 接口配置 `LLM_REASONING_EFFORT=none`、25 秒超时和一次修复重试。通过 [固定验收样本](fixtures/acceptance/v1_2_natural_language.json) 运行 30 条生成和 3 条修改。

| 指标 | 本机实测 |
|---|---:|
| Schema 合法且可渲染 | 24 / 30 |
| 节点精确率 / 召回率 | 80.9% / 62.5% |
| 连线精确率 / 召回率 / F1 | 68.2% / 56.6% / 61.9% |
| 模型草稿中未声明的物理连线 | 4 |
| 已渲染节点的素材匹配 | 65 / 70 |
| Patch 语义验收 | 1 / 3 |

模型结果低于建议门槛。报表统计原始模型流水线结果，工作台对缺少原文依据的物理连线标记待核对。最终 FastAPI 流程单独复测，解析返回需核对的连线 1 条；真实模型按照指令新增服务器的 Patch 预览和应用均返回 HTTP 200，成功创建 v2。逐项结果、各用例耗时和失败原因见 [模型验收证据](docs/evidence/v1_2_local_qwen_2b.json)。

### 决策与待验收

采用工作台级个人素材库、候选正交路径和受保护对象优先的布局策略。组合图形进入导入及导出流程，放置为单一设备节点的验收后续跟踪。Windows draw.io Desktop 及目标服务器 Docker Compose 实机验收均未验证。实现和待跟踪口径见 [V1.2 实施计划](docs/12_V1_2_IMPLEMENTATION.md) 与 [遗留问题](docs/11_OPEN_ISSUES.md)。

## 18. 自然语言拓扑中的设备数量

复现文本为「三台服务器连上联交换机1，两台设备连上联交换机2，交换机1和交换机2连防火墙，防火墙通公网」。用与截图相同结构的模型草稿复现 6 个节点和 5 条边被接收，两个数量短语都落成单个 `generic` 节点。Mock 使用同一原句返回 `LLM_INVALID_OUTPUT`。

| 阶段 | 核验目标 |
|---|---|
| 1 原文与草稿核对 | 找出明确的数量和唯一对端，展开独立节点及原文支持的连接，须确认的关系保留警告 |
| 2 解析与类型 | OpenAI-compatible 和 Mock 走各自正常入口。服务器匹配内置素材，无子类型的设备保持 `generic` |
| 3 生成与导出 | 复测原句的 9 个节点、8 条边和 XML 引用，再跑后端和前端构建回归 |

修改范围为自然语言草稿处理，沿用 GraphDocument、编辑器布局和 REST 契约。

### 实现

- `backend/app/llm/topology_text.py`、`adapter.py` 与 `prompts.py` 识别明确的设备数量。Mock 支持原句的短写连接、逗号分句及交换机编号简称。模型经有限次修复仍未返回合法草稿时，完整明确的设备清单和连接可用现有规则生成，提示 `LLM_DRAFT_RECOVERED`。
- `backend/app/llm/draft_review.py` 与 `backend/app/api/diagrams.py` 按原文展开被合并的节点、补齐明确的设备和连接，再匹配现有图标。已编号的设备保留原 ID 与名称。独立数量声明仅生成节点，同名批次、备选关系或不能确定配对时保留待核对提示。
- `backend/tests/test_counted_topology.py` 覆盖截图原句、短名称引用、数量和端点歧义、未补造端口、合法模型草稿与失败回退。导出断言覆盖真实 mxCell、端点引用和服务器原生 stencil。

### 验证

- `.venv/bin/python -m pytest backend/tests` 通过 126 项。截图原句在 Mock 和模拟合并草稿的 OpenAI-compatible 路径均通过解析、创建、下载，得到 9 个节点、8 条边。三台服务器分别使用 Cisco 服务器图标，两台类型未指定的设备分别作为 `generic`。
- `npm --prefix frontend run build` 与 `.venv/bin/python scripts/validate_fixtures.py` 通过。
- 通过 `ollama serve` 在临时回环端口使用本地 `qwen3.5:2b`，在隔离 SQLite 与文件目录通过工作台 API 复测原句。模型两次输出均为不完整 JSON，回退后解析、创建和导出通过。XML 有 9 个节点和 8 条连线，SHA-256 为 `a08dbc7ab1871818aeb5ce860508e5cd1e9d45a0d70a2be69614747b175ae287`。
- 待验收为用户线上模型网关、部署后的门户和 Windows draw.io Desktop 手工编辑。

## 19. Docker 宿主机数据和日志目录（2026-11-26）

- `deploy/compose.yaml` 默认将宿主机 `/mnt/ai-diagram/data` 和 `/mnt/ai-diagram/logs` 分别绑定到 `/data/storage` 和 `/data/logs`。`deploy/env.example` 提供 `STUDIO_DATA_DIR` 和 `STUDIO_LOG_DIR` 覆盖项。
- `deploy/Dockerfile` 加载 `deploy/logging.json`，同时输出容器日志及 `studio.log`、`access.log` 文件。每个日志文件按 10 MiB 轮转并保留 3 个轮转文件。访问日志记录时间、日志级别和 HTTP 状态。`backend/tests/test_dockerignore_guard.py` 覆盖镜像所需的日志配置。
- `deploy/README.md` 和 [部署方案](docs/09_DEPLOYMENT.md) 更新启动、备份和停服迁移步骤。复制旧卷时只读挂载源卷，对非空目的目录拒绝写入。`docs/11_OPEN_ISSUES.md` 记录目标服务器验收状态。

### 验证结果

| 检查 | 命令与实测结果 |
|---|---|
| Compose 默认路径和覆盖 | 用 Compose v2.29.7 的 `config --format json` 核对两个读写绑定挂载及目录自动创建选项。`.env` 覆盖、Shell 优先和空值回退均通过。 |
| 构建和实际挂载 | 在隔离 Linux arm64 的 Docker Engine 29.10.1、Compose v5.8.0 执行 `docker compose --progress plain build studio` 和 `docker compose up -d --wait --no-build`。镜像构建、`/health`、工作台静态页面均通过。`docker inspect` 确认两个 `/mnt/ai-diagram` 子目录已绑定并可读写。 |
| 旧卷迁移和重建 | 使用原 Compose 的命名卷配置生成测试图纸。按部署文档停服复制，校验 SQLite `PRAGMA integrity_check`，复测非空目录拒绝复制。新容器读取到原版本。执行 `docker compose up -d --no-build --force-recreate --wait` 后，下载的 `.drawio` 与迁移前 SHA-256 一致，为 `4011b5629964f6c9ef644831ec6a55da855c0062b617ed9db92adad31f8ac93a`。旧卷仍可查询。 |
| 日志 | 宿主机的两个日志文件均有实际输出，重建后继续追加。`docker compose logs studio` 可查看日志。访问日志过滤了测试请求的客户端地址和查询参数。用临时 1 KiB 阈值验证两个文件各保留 3 个轮转文件。 |
| 回归与构建 | `.venv/bin/python -m pytest backend/tests` 126 项通过，有 1 项 Starlette 弃用提示。`npm --prefix renderer test` 71 项通过，`npm --prefix frontend run build` 和 `.venv/bin/python scripts/validate_fixtures.py` 通过。容器内的 `npm ci` 报告前端依赖有 2 项审计告警（1 中危、1 高危）。 |

目标服务器上的目录权限、现有数据迁移和启动未验证。

## 20. 三机房冗余组网模板与草稿图标选择（2026-11-26）

- Cisco 主题曾把 `kind=server` 映射到 `cisco.servers.server_with_router`。固定版本 draw.io Viewer 复现了照片里的四向路由标记。`renderer/assets/themes/cisco.json` 改用 `cisco.servers.fileserver` 通用单机箱，素材库保留旧图标作为可选素材。`backend/app/importer/model_map.py` 可以识别两种原生 cell。
- `fixtures/templates/multi_site_network.graph.json` 将照片中的骨干双出口、机房分区、冗余交换与双接入整理为脱敏样例。ELK 使用层级和 A/B 顺序约束生成 28 个节点、48 条连线、3 个机房和 2 个嵌套分区。`out/multi_site_network.drawio` 是通过 Renderer 实际生成的原生图纸。
- `frontend/src/components/DraftIcons.tsx` 用现有素材目录查询图标。生成页的文本草稿及 Graph JSON 均支持单台选择、同类型批量选择和恢复默认。型号与业务类型由用户在 Graph 中确认。生成工作台给每次载入模板或解析的新草稿分配独立 `diagramId`。

### 验证结果

| 检查 | 命令与实测结果 |
|---|---|
| Schema 与渲染 | `.venv/bin/python scripts/validate_fixtures.py` 验证 5 个 Graph fixture 和预制 XML。`node renderer/dist/src/cli.js generate --input fixtures/templates/multi_site_network.graph.json --output out/multi_site_network.drawio` 生成 33 个独立顶点（含 5 个组）和 48 条独立边。`validate` 和 `quality` 通过，0 个错误，1 个 `UNKNOWN_DEVICE_TYPE` 提示对应通用图形的直播矩阵。 |
| 原生渲染 | 用清单固定的 draw.io v24.7.17 Viewer 和 Cisco stencil 在 Chrome 渲染。逐个核对服务器机箱缩略图，并打开三机房图纸确认区域、设备和带宽标签。导出文件 SHA-256 为 `311f97dbde0bc03f3995de61dcab8c776b2aabe2c23cc50dc6a1721a97c17e2c`。 |
| 工作台 | Chrome 连接本地 FastAPI 和真实 Renderer，采用 mock 解析。两次载入模板均生成独立图纸。使用同一句中文需求复跑单台换图标、恢复默认、同类批量替换和 `.drawio` 下载。比较导出的设备 `aiKind`、图标和全部边端点。 |
| 已保存图及回导 | 使用 `POST /api/v1/diagrams/{id}/import/preview` 回读复杂样例，未发现缺失端点、分组变化或未知 cell。用原 `server_with_router` 建立测试旧图，`patch/preview`、`patch/apply` 只更换指定设备的图标，v1 原始文件与 v2 的边端点校验通过。 |
| 回归 | `.venv/bin/python -m pytest backend/tests` 127 项通过，1 项 Starlette 依赖弃用提示。`npm --prefix renderer test` 71 项通过，`npm --prefix frontend run build` 通过。 |

照片中重叠的上联端点、端口号和完整型号需对照原图或链路清单核对。实际 Windows draw.io Desktop 编辑和目标服务器页面未验证。

## 21. 选图标时直接显示素材预览（2026-11-26）

- 原有缩略图接口只命中 13 张 Cisco PNG，`aws4.change_set` 等无缩略图的素材在工作台只能下载预览。`scripts/render_catalog_previews.py` 使用清单固定的 draw.io v32.7.7 Viewer 离线生成 2,276 张 PNG。`renderer/assets/previews/catalog.zip` 与已有 PNG 共同覆盖 2,289 项内置素材。
- `backend/app/api/materials.py` 用现有详情字段 `thumbnail` 和 `/shapes/{id}/thumbnail` 响应提供本地 PNG。`frontend/src/components/Materials.tsx` 共用 `MaterialPreview` 完成选图标和素材库内联显示。SVG 通过原文件显示，自定义原生素材缺少预览时显示状态提示。
- 用 `python scripts/render_catalog_previews.py --drawio-webapp ... --chrome ...` 完成批量渲染。通过 ZIP 完整性检查，并逐张解码核对 2,276 张 PNG 均有画面。`catalog.zip` 的 SHA-256 为 `5f5ebff0f4e2ff58f43891c0a5f1d0ed1f7052fc5ca8bbf631a3aba986585a8e`。
- Chrome 复测从 `cloud` 搜索选中 `aws4.change_set` 后直接显示图形，也验证了 Cisco、上传 SVG、加载失败提示和切换后的恢复。应用素材并导出 `.drawio` 后核对 `mxgraph.aws4.change_set` 与原图 48 条边。前端构建、后端 128 项（1 项 Starlette 弃用提示）和渲染器 71 项测试均通过。

目标服务器页面未验证。从 `.drawio` 提取的自定义原生素材需要独立缩略图才能内联预览。

## 22. V1.3 优化方案基线核验（2026-12-01）

[V1.3 优化方案](docs/13_V1_3_OPTIMIZATION_PLAN.md)采用 2026-12-01 提供的评审稿，保留正文。当前产品基线为 V1.2 提交 `df9a3f89ed615dc48c27ec90c8d840abbbc362b8`。工作区还包含第 21 节的原生素材预览改动。本次对齐方案和基线，产品代码尚处于 V1.2。

### 本机实测

运行环境为 macOS arm64、Node.js v22.22.1、Python 3.12.13。使用现有依赖执行以下命令。记录按已提交基线和含预览改动的工作区列出。

| 命令 | V1.2 隔离检出 | 当前工作区 |
|---|---|---|
| `npm --prefix renderer test` | 71 项通过 | 71 项通过 |
| `.venv/bin/python -m pytest backend/tests` | 127 项通过，1 条 Starlette 弃用提示 | 128 项通过，1 条同样提示 |
| `npm --prefix frontend run build` | 通过 | 通过 |
| `.venv/bin/python scripts/validate_fixtures.py` | 5 份 Graph 和 1 份预制 XML 通过 | 同左 |

以表中的 `fixtures/` 相对路径为输入，使用现有 Renderer 在临时目录生成原生图纸及报告，再执行结构校验。`$fixture`、`$drawio`、`$report` 分别为输入、输出图纸和质量报告路径。

```bash
node renderer/dist/src/cli.js generate --input "fixtures/$fixture" --output "$drawio" --report "$report"
node renderer/dist/src/cli.js validate --input "$drawio"
```

| Graph | 节点 / 边 | 命中非兜底图形 | 质量错误 / 告警 |
|---|---:|---:|---|
| `network.graph.json` | 6 / 5 | 6 / 6 | 0 / 0 |
| `templates/enterprise_network.graph.json` | 13 / 12 | 13 / 13 | 0 / 0 |
| `v1_2_network.graph.json` | 9 / 8 | 9 / 9 | 0 / 0 |
| `templates/multi_site_network.graph.json` | 28 / 48 | 27 / 28 | 0 / 1，直播矩阵触发 `UNKNOWN_DEVICE_TYPE` |
| `business.graph.json` | 5 / 4 | 5 / 5 | 0 / 0 |

五份图纸均通过 `validate`。上表的图形命中数来自 Renderer 的 `matchedShapes`，明确图标匹配率仍需单独标注真值。现有质量检查记录设备及标签碰撞，未统计连线交叉数、折点数或独立路由耗时。新旧引擎对照需固定节点位置，加入可复现的密集障碍及回导保真样例，并补齐这些指标。

### 上游核对与待验收项

- 素材清单已固定到方案引用的 `drawio-mcp` 提交。上游 Shape Search 返回 `style`、尺寸和标题，且会将部分图片相对路径改为在线地址。接入时应按本地素材 ID 返回已验证的资源，保留中文别名、收藏、个人素材和现有 API 分页。[固定版本 Shape Search](https://github.com/jgraph/drawio-mcp/blob/b7941af5541ba45edb72d6db164302294bf6cb40/shared/shape-search.js)
- 上游路由封装优先从 CDN 缓存加载代码，固定快照同时提供本地 Node、WASM 和路由 core。离线路由验证应直接使用固定资产并保留现有手工折点、端点及局部编辑保护。[固定版本路由适配](https://github.com/jgraph/drawio-mcp/blob/b7941af5541ba45edb72d6db164302294bf6cb40/mcp-tool-server/src/libavoid-pass.js) · [本地资源说明](https://github.com/jgraph/drawio-mcp/blob/b7941af5541ba45edb72d6db164302294bf6cb40/mcp-tool-server/vendor/libavoid/README.md)
- 当前导入支持受限解压的单页 XML，并安全拒绝多页文件。V1.3 的多页定向修改需要保真验证，原始快照、非目标页和未知 cell 继续受保护。
- 真实模型复跑、libavoid 对照、Windows draw.io Desktop 和目标环境均待验收。旧 2B 模型与部署实测在[遗留问题](docs/11_OPEN_ISSUES.md)中持续跟踪。

## 23. V1.3 分阶段实现与验证（2026-12-01）

基线为 V1.2 提交 `df9a3f89ed615dc48c27ec90c8d840abbbc362b8`。开发按[优化方案第 9 节](docs/13_V1_3_OPTIMIZATION_PLAN.md#9-实施顺序与验收)推进。现有 GraphDocument 1.0/1.1、GraphPatch 和版本目录继续使用。新引擎为可选配置，默认值为 `SHAPE_SEARCH_ENGINE=legacy`、`ROUTING_ENGINE=legacy`、`LLM_RESPONSE_FORMAT=json_object`。

| 阶段 | 实现与验证 |
|---|---|
| 基线与素材 | 固定 6 份 Graph 和现有自然语言真值。官方 Shape Search 经现有 Renderer CLI 返回本地素材 ID，保留中文别名、个人素材、收藏、过滤和分页。测试覆盖精确 ID、拼写误差和素材详情。 |
| 线路由与质量 | 本地 libavoid 提供正交候选，保留端点、明确直线、手工折点和保护节点。按碰撞优先判断候选，兼顾交叉、折点和长度。增量仅计算受影响线路，求解不可用或超出批量范围时沿用现有路径。质量报告记录实际引擎、上游提交、一次有限避障尝试、前后碰撞、交叉、折点、长度与耗时。 |
| XML 与版本 | 支持选定 `pageId` 的多页回导及续编，后端验证页数、各页 cell 和合计解压大小。压缩目标页续编后保持压缩，非目标页按原字节保留。CLI `repair` 写入独立候选文件并报告修复，现有版本预览和乐观锁继续保护原文件。 |
| AI 语义 | 原生 JSON Schema 响应可选，供应商拒绝时回到兼容路径。快速路径的 Prompt 保留语义规则，Schema 从响应格式传递；回退时把完整契约放回 Prompt。Patch 预览支持内容、样式和布局范围，服务端拒绝超范围变更及布局请求解除锁定。 |
| 扩展类型试验 | 固定上游的 Semantic 及 Convert 在断网环境通过流程图、泳道图、ER、Mermaid 时序图、PlantUML 时序图 5 个 XML 生产和回读试验。已有导入器无法映射大部分专属对象，GraphDocument 仍只支持两种正式图纸类型。[策略试验证据](docs/evidence/v1_3_strategy_trials.json) |

### 验证

| 命令或环境 | 实测结果 |
|---|---|
| `npm --prefix renderer test` | 72 项通过 |
| `.venv/bin/python -m pytest backend/tests -o addopts='' -q` | 133 项通过，1 条 Starlette 弃用提示 |
| `npm --prefix frontend run build` | 构建通过 |
| `.venv/bin/python scripts/validate_fixtures.py` | 6 份 Graph 与 1 份预制 XML 通过 |
| `sandbox-exec -p '(version 1) (allow default) (deny network*)' .venv/bin/python scripts/benchmark_v1_3_routing.py --xsd --output docs/evidence/v1_3_routing.json` | 18 次断网绘图均通过结构和本地 XSD 校验。每份样例三种引擎的节点几何、cell ID、分组和端点一致。[路由证据](docs/evidence/v1_3_routing.json) |
| 临时 FastAPI 和本机 Chrome | 启动、避障图生成、浏览器多页选择、回导提交及主题修改通过。导出核对参考页原字节。模糊搜索 `aws change sets` 命中 `aws4.change_set`，内联 PNG 实际解码与收藏通过。 |
| `docker build --progress plain --tag ai-diagram-studio:latest --file deploy/Dockerfile .` | 隔离 Linux arm64，Docker Engine 29.10.1、Compose v5.8.1，实际构建并启动通过。 |
| `docker compose up -d --wait --no-build` 及 `--force-recreate` | 数据和日志写入测试宿主机目录。重建前后下载 SHA-256 均为 `b87c098dbd40fc1861dd7035f18dfedb64a1e28cc00dc774a8ea69a7d348e3d9`。 |
| `docker run --network none` | 断网容器内健康检查、官方素材检索、PNG 预览、libavoid 避障和下载通过，导出哈希与 Compose 一致。 |
| `shasum -a 256 -c SHA256SUMS` | 11 项固定的上游文件与许可证校验通过。[上游版本与许可](renderer/vendor/drawio-mcp/README.md) |

密集障碍样例中，`auto` 的设备或文字碰撞从 2 降到 0，折点从 1 增至 5，路径总长从 778.1 增至 1010.1。三机房样例的 32 个严格内部交叉未改善，该样例的设备与文字碰撞原为 0。现阶段保留原路由作为默认值。

### 真实模型结果

本机 Ollama 0.40.11，`qwen3.5:2b` 模型摘要前缀 `0689d44085e0`，4K 上下文、`reasoning_effort=none`、原生 JSON Schema、补一次语义修复。固定基础集包含 30 条生成和 3 条 Patch，附加复杂集的分母为 2。

| 口径 | 可渲染 | 节点 F1 | 连线 F1 | Patch | Token 总数 |
|---|---:|---:|---:|---:|---:|
| 完整 Schema 同时出现在 Prompt 和响应格式 | 29 / 30 | 71.4% | 59.4% | 1 / 3 | 134,111 |
| 原生路径精简 Prompt | 30 / 30 | 66.7% | 56.6% | 2 / 3 | 49,282 |
| 原生路径精简 Prompt，附加复杂集 | 1 / 2 | 11.1% | 26.7% | — | 2,173 |

精简 Prompt 后，基础集仍存在 9 条真值之外的草稿物理连线。附加复杂集有 1 条请求达到 40 秒超时。2B 模型低于方案语义门槛，保留现有兼容响应默认值。[基础集原始记录](docs/evidence/v1_3_local_qwen_2b.json) · [基础集精简后](docs/evidence/v1_3_local_qwen_2b_compact.json) · [复杂集原始记录](docs/evidence/v1_3_local_qwen_2b_complex.json) · [复杂集精简后](docs/evidence/v1_3_local_qwen_2b_compact_complex.json)

### 待验收

- 9B 模型的官方 Ollama 下载重定向被网络检查拒绝。现有 2B 模型能用于本机回归，目标模型质量和部署延迟仍待核对。
- Windows draw.io Desktop 实机验收为 BLOCKED。目标服务器尚未部署验证。
- 扩展图纸类型等待稳定的业务契约与语义回读，试验工具可独立复现。
