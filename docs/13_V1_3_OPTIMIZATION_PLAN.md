# Ai-Diagram V1.3 系统架构优化与工程实施方案

版本：V1.3（拟实施）  |  日期：2026-12-01  |  用途：技术评审 / Codex 开发

# 1. 执行摘要

保留 V1.2 业务架构与统一图模型，将 drawio-mcp 的检索、线路由及 XML 工具作为可替换的底层能力，优先改善专业图标匹配、密集拓扑连线和生成质量。不将 MCP 协议作为内部绘图强制依赖，不重新开发桌面编辑器。

| 决策项 | 本次结论 |
| --- | --- |
| 核心系统 | React + FastAPI + Node.js Renderer + SQLite / 文件版本库保持不变 |
| 绘图主链路 | GraphDocument / GraphPatch → 样式解析 → ELK 布局 → 受控路由 → XML → 质量检查 |
| 官方能力 | 复用本地固定版本 Shape Search、libavoid、XML 工具；语义绘图按图纸类型试验 |
| 交付方式 | 原生 .drawio 文件，Windows draw.io Desktop 编辑和回读 |
| 排除事项 | 不新增独立 MCP 服务为必需依赖；不切换 EDDX/PPT，不建设 Web 画布编辑器 |

## 阅读索引

2. 现状与证据（第 2 页） · 3. 目标架构（第 3 页） · 4. 图标与主题（第 4 页） · 5. 布局与线路由（第 5 页） · 6. AI 与图纸类型（第 6 页） · 7. XML 与质量闭环（第 7 页） · 8. 工程部署与接口（第 8 页） · 9. 实施任务与验收（第 9 页） · 10. Codex 指令与来源（第 10 页）

状态说明：本文为拟实施方案，已核对两个仓库源码及既有测试记录；未运行新旧引擎对照实验，也未实际执行 Windows Desktop 验收。新增设计、门槛及目录均为建议，不表示已经完成。

# 2. 现状分析与源码证据

| 仓库 | 读取基线 |
| --- | --- |
| ttonghao-thao/Ai-Diagram | df9a3f89ed615dc48c27ec90c8d840abbbc362b8；2026-11-26；V1.2 |
| jgraph/drawio-mcp | b7941af5541ba45edb72d6db164302294bf6cb40；2026-11-23；Tool 1.13.1 / App 1.11.0 |

V1.2 已实现网络角色分层、主题、官方图形索引、个人素材、局部布局、版本管理和未知 XML 保护。官方素材 manifest 甚至已经固定到上述同一上游提交，因此无需重建素材库。

| 现有模块 / 证据 | 结论与改造方向 |
| --- | --- |
| renderer/src/shapes/resolve.ts；backend/app/services/materials.py | 已有主题和优先级解析；检索目前是关键词匹配，增强官方搜索与候选排序。 |
| renderer/src/layout/elkLayout.ts、localLayout.ts、networkTier.ts | 保留专业层级、锁定与局部布局。 |
| renderer/src/routing/edgeRouter.ts | 有限候选折线；引入 libavoid 验证避障效果。 |
| renderer/src/cli.ts；backend/app/services/renderer.py | 现有 Python 调用 Node CLI；扩展命令和上下文，不拆微服务。 |
| backend/app/services/diagram_changes.py | 已有原始 XML、手工样式、位置和未知对象保护；保留。 |
| backend/app/llm/adapter.py；docs/11_OPEN_ISSUES.md | 当前真实模型质量不足；应复跑测试，增强语义校验。 |

## 2.1 已记录的模型基线

| 本地 qwen3.5:2b 既有指标 | 结果 |
| --- | --- |
| 可渲染图纸 | 24/30（80%） |
| 节点精确率 / 连线 F1 | 80.9% / 61.9% |
| Patch 通过 | 1/3 |

来源：docs/11_OPEN_ISSUES.md 与 docs/evidence/v1_2_local_qwen_2b.json（项目报告）。Windows Desktop 仍未验证；隔离 Linux 已有部署验证记录，目标服务器仍待核对。

# 3. 目标系统架构

| 层次 | 目标职责与技术 |
| --- | --- |
| Web 工作台 | React：自然语言、Graph 草稿、图标选择、模板、导入、质量报告、下载 |
| 业务编排 | FastAPI：图纸、版本、权限边界、LLM 调用、草稿复核、生成和修改事务 |
| 语义契约 | GraphDocument 1.0/1.1 兼容、GraphPatch、布局约束、视觉状态 |
| Renderer | Node/TS：Shape Resolver、Theme、ELK、libavoid、XML Engine、Quality Engine |
| 上游适配 | 固定官方 Shape Search / Icon Resolver / WASM / XML Utilities；可选 Semantic/Convert |
| 持久化与终端 | SQLite + 文件版本；Windows draw.io Desktop 打开、编辑、保存、回导 |

## 3.1 主流程与边界

```text
用户描述 / Graph JSON / 已有 .drawio
       ↓
FastAPI → 语义解析 / GraphPatch → 校验与复核
       ↓
Renderer → 图标/主题解析 → 布局 → 线路由
       ↓
XML 生成或定向修改 → 质量检查 → 版本提交
       ↓
原生 .drawio 下载 → Windows Desktop 编辑
       └── 回导、差异预览、增量修改 ──→ FastAPI
```

新图以已确认 Graph 为语义来源；存量编辑以最新原始 XML 与 Graph/Visual State 映射共同为基线。禁止将 XML 整体重生成作为默认修改方式。

## 3.2 官方集成模式

Tool Server 的 open_drawio_xml 返回网页打开链接，即便 DRAWIO_BROWSER=off 仍是 URL；不等同于本地 .drawio 生成接口。App Server 提供交互预览和下载，但当前无需依赖。官方 shared 不是承诺稳定 API 的 SDK，必须通过内部适配层封装。

保留未来对外 MCP 接口的可能性：若 Codex 或其他助手需远程调用 Ai-Diagram，可包装现有服务接口，但不属于核心升级必需项。

# 4. 专业图标与主题优化

目标：在不改变设备语义和拓扑的前提下，提升图标匹配质量，减少模型猜测不存在的 stencil 标识，确保同一主题的视觉一致性。

## 4.1 图标选择流程

```text
设备名称 → deviceType / networkRole / iconFamily
  → 明确指定 / 已有保护 / 用户素材 / 主题映射
  → 官方 Shape Search（候选检索）
  → 主题、设备类型、兼容性及安全过滤
  → 确定 shapeId、style、默认宽高、来源与告警
```

| 优先级 | 选择策略 |
| --- | --- |
| 1 | 保留原图手工锁定的样式；明确授权修改时解除对应保护 |
| 2 | 本次用户明确指定且有效的素材 |
| 3 | 用户个人素材、默认映射和偏好 |
| 4 | 当前主题标准图标 |
| 5 | 官方搜索候选（仅在规则不能确定时供模型或用户选择） |
| 6 | 通用图标兜底，记录未知类型或歧义 |

## 4.2 实施细节

复用 shared/shape-search.js、shared/icon-resolver.js；官方搜索索引沿用 renderer/assets/catalogs/manifest.json 的固定来源。建立现有索引格式与上游搜索格式的适配，保留中文别名、素材收藏、主题过滤和原有 REST 行为。搜索与渲染共用同一素材标识及版本；不得直接信任 LLM 输出的任意 style 字符串。

主题继续维护 Cisco、Telecom、Modern、Networks、Business 等既有配置；统一图标族、默认尺寸、字体、容器、线型、箭头和配色。尺寸计算区分图标实体、标签和外接框。内置 stencil 优先，自定义 SVG 继续安全校验；离线检查目标 Desktop 的形状兼容性。

验收：常见设备和中文同义词、指定 Cisco 样式、同类批量选图、手工选图后回导、未知图标兜底；确保图标变化不会改变节点 ID、分组或边端点。

# 5. 布局与线路由升级

保留现有 ELK、网络角色分层、锁定节点和局部布局。官方 ELK 仅作为对照，不能覆盖现有 rank/order、分组、手工坐标等专业约束。

| 场景 | 策略 |
| --- | --- |
| 网络拓扑 / 业务架构 | 现有 ELK + 角色、分层、分组与顺序约束 |
| 同类服务器 / 树形图 | 保留或扩展 Grid / Row、Tree 策略 |
| 明确直线、手工折点 | 保留，不自动改为正交线 |
| 自动或正交线存在障碍 | libavoid 候选路由；失败时原有 edgeRouter 兜底 |
| 局部修改 | 仅对授权边及受影响区域路由，保护其余坐标与折点 |

## 5.1 libavoid 适配实现

上游 mcp-tool-server/src/libavoid-pass.js 提供 routeXml(xml)，使用 Node + WASM，处理固定连接点和父容器偏移。建议先验证直接调用其底层路由 core 或受控 XML pass；优先输出现有 Renderer 可接收的 edgeId → waypoints 映射，避免全图 XML 重写。

输入：节点绝对几何、标签外接框、额外障碍、端口约束、原有折点和可修改边集合。输出：受影响边的路径、诊断及失败原因。转回父容器相对坐标时核对边坐标系；固定端点、边 ID 与连接关系必须不变。

官方 Tool Server 的 postLayout: elk 和 routing: libavoid 是替代选项；内部组合须自行适配。对正交路径的质量判断应同时考虑设备/标签碰撞、边交叉、折点数与线路长度，不能以最短路径为唯一目标。

## 5.2 新旧引擎对照

同一 Graph、主题和节点位置下，分别执行原路由与 libavoid，记录碰撞、交叉、折点、耗时。复杂双链路可存在不可避免的交叉，不要求理论上不可能的零交叉。

保护规则：不得为了避障移动锁定设备、替换逻辑端点或更改用户指定直线/手工路径。无法解决时返回质量告警；如需移动锁定对象，必须明确授权。

# 6. AI 语义理解与绘图策略

当前 2B 模型的真实测试表现不足以作为生产基线。建议先以 9B 或更强模型使用现有 30 条样例及新增复杂样例复跑，再以准确率、耗时和 Token 成本选型。无需因图标/路由升级新增多模态模型。

| 任务路由 | 输出与执行 |
| --- | --- |
| CREATE | 完整 GraphDocument；识别设备、分组、真实连接 |
| PATCH | GraphPatch；只修改明确授权对象 |
| RESTYLE | 主题、shapeId、样式变更；不得改拓扑 |
| RELAYOUT | 布局约束及受影响对象；保留锁定状态 |
| 待确认 | 缺失端点、连接歧义、冲突约束或低置信素材；草稿复核 |

模型输出使用 JSON Schema / 结构化响应能力（供应商支持时），后端仍执行 schema、引用、语义及变更范围校验。现有 OpenAI-compatible adapter 保留；可按需提供设备字典、布局规则、少量图标候选和官方参考片段，不注入整份 XML 长文。

## 6.1 图纸类型策略路由

| 图纸类型 | 生成策略 |
| --- | --- |
| 网络拓扑、系统架构 | 现有 Graph + ELK + 受控路由；主路径 |
| 流程图、泳道图 | 评估官方 Semantic Engine，验证 native XML 与回读 |
| 时序图 | 评估 shared/convert 的 Mermaid / PlantUML 转换 |
| ER 图 | 评估 Semantic / Mermaid，保留字段和关系语义 |

官方 semantic 格式文档显示 ER、Architecture、Network、Flowchart、Swimlane 已实现，但 App Server 默认仅提供部分类型，其余为试验入口。不得声称所有规划类型均支持。类型扩展为独立策略，先验证编辑与回读语义契约，再纳入正式工作流。

复杂网络不强制转换 Mermaid；高级类型需要专属数据约束时应版本化扩展，禁止把无法表达的信息静默丢弃。

# 7. XML 双向转换与质量闭环

## 7.1 文件处理

| 能力 | 实现要求 |
| --- | --- |
| 首次生成 | 保留 xmlWriter.ts；结构校验结合官方 mxfile.xsd、现有 schema / 业务校验。 |
| 格式规范化 / 修复 | 使用 shared/normalize-model.js、repair-xml.js 的适配；限生成或明确许可的范围，记录差异。 |
| 多页与压缩 | 参考 pages.js 的有界解压和原子写入；按 pageId 定位，非目标页不改动。 |
| 增量编辑 | 保留 Python XML 定向修改、稳定 ID 映射、Visual State；未知 cell、样式、折点和用户布局保持。 |
| 版本事务 | 预览基线校验，质量通过后原子提交；失败回滚，不覆盖当前版本。 |

## 7.2 质量检查与有限修复

| 检查 | 失败策略 |
| --- | --- |
| 节点/边、端点、ID 或包含关系不一致 | 阻止交付；返回语义或 XML 校验错误 |
| 非预期重叠、线穿设备/标签 | 授权范围内重新布局/路由并复检 |
| 主题/图标歧义或标签遮挡 | 输出告警；候选替换或局部调整 |
| 锁定位置或手工折点被修改 | 阻止提交，返回冲突 |
| 未知对象或非目标页改变 | 阻止未经授权的修改 |

建议最多自动修复两轮，仍不合格时明确区分阻断错误与视觉告警，不循环、不擅自改拓扑。质量报告包含问题代码、对象 ID、严重度、所用引擎、修复次数及前后指标。

XSD 合法性并不代表业务关系正确；原生 XML 检查也不能替代 Windows Desktop 打开、拖动、连接吸附、保存和回导的实际测试。

# 8. 工程接口、代码与部署

| 改造位置（建议） | 职责 |
| --- | --- |
| renderer/src/upstream/ | shapeSearchAdapter.ts、libavoidAdapter.ts、xmlAdapter.ts、semanticAdapter.ts |
| renderer/src/shapes/ | 保留 catalog.ts、resolve.ts；新增候选 ranking.ts |
| renderer/src/routing/ | 保留 edgeRouter.ts；新增 libavoidRouter.ts |
| renderer/src/strategy/ | 不同图纸类型的策略适配 |
| backend/app/llm/ | 保留 adapter.py、prompts.py、draft_review.py；增加 intent_router.py |
| renderer/vendor/drawio-mcp/ | 固定上游文件、WASM、版本及许可；不直接依赖不稳定内部路径 |

## 8.1 接口兼容与配置

保留现有 /api/v1/diagrams/parse、/{id}/layout、/{id}/quality、/{id}/import/preview 及 shapes/search、themes、preferences、版本与 Patch 接口。现有 CLI generate、resolve、quality、validate 继续工作；扩展可选上下文及诊断字段，不破坏原响应。

建议引擎配置项（命名为提案）：routingEngine=legacy|libavoid|auto，shapeSearchEngine=legacy|official，diagramStrategy=graph|semantic|convert；默认保持已验证行为，灰度通过后切换。持久化图纸记录实际引擎与上游版本，回滚不影响历史文件。

## 8.2 部署与安全

延续现有 Docker Compose：React + FastAPI + Node Renderer，同一服务部署边界；SQLite 与文件卷持久化；外部或私有 LLM 通过 OpenAI-compatible API 接入。不新增必需 MCP 容器或 draw.io 服务端，不需要绘图 GPU。

在构建时准备固定的官方索引、代码和 WASM；记录 commit、SHA256、许可证。禁止沿用上游 CDN 下载后执行的动态机制；本地固定路由 core，禁用在线图标补充，验证断网运行。主仓库 Apache-2.0，libavoid-js LGPL-2.1-or-later，厂商图标许可需分别审核。

私有化拓扑采用可信模型，继续限制 XML/SVG 体积和路径、拒绝危险内容；公网部署前补齐鉴权及用户隔离。

# 9. 实施顺序与验收

| 顺序 | 任务与交付 |
| --- | --- |
| 1 | 冻结 V1.2 基线、官方版本、现有测试；建立固定样本和指标。 |
| 2 | 官方 Shape Search 适配、排序、图标和主题验证。 |
| 3 | libavoid 本地适配、路由保护、对照测试、可配置回滚。 |
| 4 | XML 修复/校验、多页与压缩处理、保真和回读测试。 |
| 5 | LLM 任务路由、结构化输出、关系复核及真实模型复跑。 |
| 6 | 扩展质量报告、两轮有限修复、事务保护。 |
| 7 | 独立 Semantic / Mermaid / PlantUML 策略，按类型验证。 |
| 8 | 端到端回归、容器离线/目标环境、Windows Desktop 人工验收。 |

## 9.1 建议质量门槛（非实测）

| 指标 | 目标 |
| --- | --- |
| 已确认 Graph 节点与连接保真率 | 100% |
| JSON Schema 合法率 / 明确图标匹配率 | ≥99% / ≥98% |
| 自然语言节点 F1 / 连线 F1 | 均 ≥98%（需固定真值集） |
| 典型样本非预期重叠、线穿非关联设备 | 0；不可解约束明确告警 |
| 未授权锁定位置、已有图标和连接改动 | 0 |
| 原有测试回归通过率 | 100% |

样本至少包含简单网络、企业网络、28 节点/48 物理边三机房模板、业务架构、回导人工调整图纸。另记录交叉数量、标签碰撞、耗时、模型 Token，比较同一输入的新旧引擎；目标阈值须由实测确认。

Desktop 验收需真实打开、图标显示、拖动设备后边仍连接、保存回导、局部修改保真；记录实际版本、样例、操作及结果，未执行标记 BLOCKED。

# 10. Codex 实施指令与参考来源

任务：在现有 Ai-Diagram V1.2 上实现 V1.3，先阅读 AGENTS.md、现行架构、实施报告、遗留问题与实际代码；不得重新建设项目或改变已确认部署和文件交付边界。

按照第 9 节顺序实施。每阶段需提交可执行代码、自动化测试、必要样例和证据。复用官方能力前确认真实函数、依赖、许可和离线可运行性；通过适配层接入，不强制内部 MCP。保留现有 GraphDocument、GraphPatch、稳定 ID、原始 XML、手工样式和局部布局保护。

新增功能需保持 REST/CLI 兼容和可配置回退。使用同一批固定 Graph 与自然语言真值样本比较质量。更新当前架构说明、实施报告和遗留台账，明确现行与历史设计，禁止重复堆积互相矛盾的文档。未验证事项必须标明，不能以 mock 或 XML 检查替代真实模型、部署与 Desktop 验收。

## 10.1 参考来源（固定版本）

[A] Ai-Diagram： https://github.com/ttonghao-thao/Ai-Diagram
提交 df9a3f89ed615dc48c27ec90c8d840abbbc362b8
关键文件：docs/12_V1_2_IMPLEMENTATION.md、docs/11_OPEN_ISSUES.md、renderer/assets/catalogs/manifest.json、renderer/src/shapes/resolve.ts、renderer/src/routing/edgeRouter.ts、renderer/src/cli.ts、backend/app/services/materials.py、backend/app/services/diagram_changes.py、backend/app/llm/adapter.py。

[B] drawio-mcp： https://github.com/jgraph/drawio-mcp
提交 b7941af5541ba45edb72d6db164302294bf6cb40
关键文件：docs/tool-server-tools.md、docs/app-server-tools.md、shared/shape-search.js、shared/semantic/FORMAT.md、mcp-tool-server/src/libavoid-pass.js、src/elk-pass.js、src/pages.js、vendor/libavoid/README.md（后三个相对 mcp-tool-server）。

## 10.2 待验证与决策边界

尚未实际运行官方算法对照；libavoid 适配、搜索索引转换、复杂 XML 多页保真、扩展类型语义回读和 Desktop 兼容均是实施验证项。默认引擎切换以实测为准。本文未修改仓库或旧实施包；版本号、配置名、验收阈值为本方案建议。
