# V2.0 专业图纸生成实施与验收

## Compose 构建修复

目标构建在抓取官方 drawio-mcp 时收到 `GnuTLS recv error (-110)`，并行的 pip 步骤随镜像构建终止而取消。修复顺序为核对固定上游内容、让 Docker 与裸机安装共用仓库内的锁定资源、验证完整 Compose 构建和两项官方服务。部署命令与存储挂载沿用当前约定。[部署手册](docs/09_DEPLOYMENT.md)

- 源码归档内的 146 个文件逐一与固定 Git 树核对，ELK 解压后沿用原 SHA-256。损坏的源码归档或 ELK 均在解包源码前被拒绝。用新安装的官方服务运行后端回归，结果为 146 项通过。
- 隔离 Linux arm64、Docker Compose v5.8.1 实际运行 `docker compose --env-file deploy/.env -f deploy/compose.yaml up -d --build --wait`。新安装层执行完成，镜像 `sha256:c8efb6b379c36ddddb1ee3dc3dc262ae73ed680100586c7424eec6c6f78d8b6c` 达到 healthy。网络图导出请求为 `1945be335c5448c38cd31dfcd51b8552`，时序转换请求为 `065e1f05952a48bc8ad71abfddda7e64`。
- 使用已预热的 npm 缓存，在 `--network none` 下重新运行安装脚本。最终镜像同样在断网下启动，两个 MCP 会话均 ready，网络图导出 SHA-256 仍为 `dcb4f365c85f2dbd143b568c83cc67fd587b08a795e77d2547f4d402dbaf8394`，时序转换通过。生产首次构建仍需访问依赖源，目标服务器构建待复验。

## 基线与实施顺序

2026-12-02 开工时，本地、tracking 和实际远端 `main` 均指向 `7446f5c3b12f9d1d7ac74ef54c0a4d9939302774`。工作树已有未提交的官方引擎替换。本轮从该工作树建立隔离基线并复跑，最终提交一并包含引擎替换和 V2.0 优化。

固定上游提交 `b7941af5541ba45edb72d6db164302294bf6cb40`，Tool Server `1.13.1` 与 App Server `1.11.0`。ELK bundle SHA-256 为 `95856210cd397f3dc0bdabbf697a86e79ac7e116ee29c0e0a8606f540950e522`。启动中的两个官方 stdio 进程实际返回工具清单并完成健康探测。[安装](deploy/install-drawio-mcp.sh) · [官方固定源码](https://github.com/jgraph/drawio-mcp/tree/b7941af5541ba45edb72d6db164302294bf6cb40)

| 顺序 | 实施与验证 |
|---|---|
| 1 | 固定当前工作树、原始模型结果、30+2 条输入和真值，运行同配置基线 |
| 2 | 扩展原文核对、设备和物理多边语义、确认状态及 DrawingPlan |
| 3 | 验证官方候选绑定、主题尺寸、中文标签、端口、带宽和线型 |
| 4 | 验证 AUTO 和 PRECISE、显式坐标、规定槽位与原三机房约束 |
| 5 | 按最终 XML 验证语义和硬约束，检查视觉、有限修正与版本保护 |
| 6 | 跑真实模型、直接 Graph、官方 Viewer、Chrome 工作台和隔离 Compose |
| 7 | 统一现行文档，保留合成证据和代码提交。Windows 与目标服务器状态独立登记 |

## 原先 12 个未交付样例

下表依据原始首轮报告和逐例 JSON。形如“1/3/3”的数字依次为正确、多出、缺少。11 例停于草稿确认，其中 3 例的节点和边均符合真值。 `L10` 停于模型请求。首轮逐例记录包含计分和停止点，触发细节依据隔离复跑保存的草稿。MCP、图标、布局和质量另由已确认 Graph 核对。

| 用例 | 主因 | 原始观测与对应处理 |
|---|---|---|
| L02 | SEMANTIC | 边 0/5/3。恢复明确的三条边，应用横向编号顺序与同一水平线 |
| L03 | SEMANTIC | 节点 0/3/4，边 1/1/2。按原名恢复逐段明示的公网链路 |
| L07 | CONFIRMATION | 节点和边与真值一致，仍要求确认。按明确中心关系选择放射槽位 |
| L09 | SEMANTIC | 两条边均正确，两类节点与真值不匹配。按 VPN 网关、摄像头别名识别，并保留其余关系未指定 |
| L10 | PARSE | 60,016 ms 后 `LLM_UNAVAILABLE`。同配置复跑成功，新增完整明示句式的受限草稿恢复 |
| L15 | CONFIRMATION | 节点和边与真值一致。复跑出现无线接入点识别偏差，后续回归复现模型重复节点。按原文将区域成员和连接分别核对 |
| L16 | SEMANTIC | 边 0/2/2。明确生成到两台服务器的边，再检查底部同排和隐藏标签 |
| L17 | SEMANTIC | 边 0/3/1。绝对上下关系与“仅连接”分别处理 |
| L19 | SEMANTIC | 3 条额外物理边。按英文源句固定节点名称和两条真实边 |
| L20 | CONFIRMATION | 3 节点、2 边正确，隔离复跑仍触发确认。复核英文被动关系和明确的单一代词指代 |
| L21 | SEMANTIC | 2 个设备和 1 条边均未命中。确认英文无线接入点别名；后续真实绘图验证改进外置标签留白 |
| L28 | SEMANTIC | 节点正确，多出 1 条业务边。明确否定调用或数据关系，交付 0 条边 |

复杂用例 V13-L01 的已知冗余连接可核实。V13-L02 明确说明配对和链路尚未确定，属于合理确认。确认流程验证只保存原文已明确的两条边。[原始与复跑数据](docs/evidence/v2/baseline.json) · [复杂确认轨迹](docs/evidence/v2/natural-confirmation.json)

## 固定语料对照

各批次使用同一输入及真值、Ollama `qwen3.5:2b`、`json_schema`、推理参数 `none`、温度 0。每批完整执行一次。设备按名称与类型、边按名称映射后的端点与类型计分。物理端点无向，重边按多重集合统计。文件交付要求实际 REST 保存和导出原生文件。正式指标包括全部输入，待确认留在原分母。

| 批次 | 基础交付 | 节点 F1 | 边 F1 | 复杂交付 | Patch 保存 |
|---|---:|---:|---:|---:|---:|
| 原工作树首次记录 | 18/30 | 67.8% | 57.4% | 0/2 | 2/3 |
| 开工隔离复跑 | 22/30 | 62.9% | 63.6% | 0/2 | 3/3 |
| V2.0 真实模型与官方 MCP | 30/30 | 100% | 100% | 1/2，另 1 例按要求待确认 | 3/3 |

V2.0 两条复杂草稿对已知节点和边均达到 100% F1。单独确认 V13-L02 后保存成功，自动交付仍计为 1/2。基础集端到端 p50/p95 从隔离基线的 13.98/31.15 s 变为 14.13/20.26 s。V2.0 模型总 token p50/p95 为 1,483/1,741，命中进程素材缓存后的每例 MCP 调用数 p50/p95 为 1/1。基线的 token 与逐例工具数未测量。相同模型的首轮与隔离复跑有波动，表内保留两次基线。[基础模型报告](docs/evidence/v2/model-base.json) · [复杂模型报告](docs/evidence/v2/model-complex.json)

通过真值直接提交 Graph 的 32 例全部导出并逐节点、分组和端点核对。固定图标人工真值 52/52 命中，覆盖 Cisco 经典、Networks、Modern、Telecom 和显式选图。三机房的直播矩阵、基础集的光线路终端与分光器等缺少适配候选，相关图纸报告保留通用图形告警。[确认 Graph、真值和代表样例报告](docs/evidence/v2/graphs.json)

## 实际渲染与部署

- Chrome 使用官方 draw.io Viewer 渲染 20 个原生文件，记录有效 stencil、标签边界和线路路径。三机房原约束覆盖 28 个节点、5 个容器、48 条边，设备重叠、标签重叠和穿越非关联设备均为 0，仍有 97 处边间交叉和 41 处共享线段。[原生三机房图](docs/evidence/v2/files/three-sites.drawio) · [实际截图](docs/evidence/v2/files/three-sites.png) · [渲染报告](docs/evidence/v2/browser-rendering.json)
- 企业网络、水平排序与放射、双核心、IPTV 主备、平行直线带宽、障碍路由，以及流程、泳道、时序、ER 均有原生和渲染文件。障碍样例保留固定坐标和锚点，官方 libavoid 修正后设备穿越为 0。[逐例文件、质量与脱敏 MCP 日志](docs/evidence/v2/case-evidence.zip)
- Chrome 工作台通过真实模型生成并下载 v1，模拟移动后回导 v2，应用 Patch 到 v3，核对 v1 原字节、v3 手工坐标、素材内联图与时序转换。后端回归覆盖压缩页、未知图元、手工折点、并发版本、候选确认以及暂停 MCP 后的 504、不可用 503 与重连。[工作台记录](docs/evidence/v2/workbench.json)
- 隔离 Linux arm64 Compose v5.8.1 构建、自动启动、生成、历史图纸续编和重建通过。重建后 v1 与三机房文件 SHA-256 相同。相同镜像以 `--network none` 启动后在容器内绘制网络并转换时序。[部署记录](docs/evidence/v2/deployment.json)

后端 145 项测试通过，有一条 Starlette/AnyIO 弃用提示。前端生产构建、Graph/XML fixtures、Ruff 未使用引用检查、Python 编译和 Git diff 校验通过。Windows Desktop 实机与目标服务器升级均为 **BLOCKED**。待实测步骤见 [验证手册](docs/10_VERIFICATION_MANUAL.md)。
