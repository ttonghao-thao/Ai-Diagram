# 历史错误与纠偏

只记录有对话、源码、提交或实测证据的经过。现行技术决定独立维护在 [DECISIONS.md](DECISIONS.md)。证据可能描述旧版本，当前处理以对应源码和 [状态](CURRENT_STATUS.md) 为准。

| 记录 | 原始问题和原因 | 已验证处理与后续约束 | 证据 |
|---|---|---|---|
| L-01 方案未实施 | 将有实施指令的 V1.3 附件按归档和基线核对交付。用户追问为什么没有编码 | 先检查附件的交付指令和阶段闸门。明确执行范围后完成各阶段，并区分代码、试验与实机验收 | [方案 §10](docs/archive/13_V1_3_OPTIMIZATION_PLAN.md#10-codex-实施指令与参考来源) · [实施记录 §22–23](docs/archive/IMPLEMENTATION_REPORT_2026-12-01.md#22-v13-优化方案基线核验2026-12-01) |
| L-02 容器缺失包 | 两次从 `.dockerignore` 解释 `app.storage` 缺失。实际服务器克隆的 Git 树缺包，根因是 `.gitignore` 裸名 `storage/` | 补交运行包，只锚定运行数据路径。容器故障先核对已提交树、克隆、镜像内容，再定位忽略规则。发布时核对本地、tracking 和远端 ref | [实机记录 §12.4–12.5](docs/archive/IMPLEMENTATION_REPORT_2026-12-01.md#125-容器运行时的最终根因2026-11-23-第二次修正) · [守卫测试](backend/tests/test_dockerignore_guard.py) |
| L-03 相对路径覆盖 | 部署 `.env` 中的宿主机相对路径覆盖 Dockerfile 中的容器绝对路径，导致找不到 Renderer 或数据写错位置 | 容器运行路径沿用镜像内置配置。宿主路径通过专用绑定变量覆盖，并核对容器内真实路径和导出文件 | [实机记录 §12.5](docs/archive/IMPLEMENTATION_REPORT_2026-12-01.md#125-容器运行时的最终根因2026-11-23-第二次修正) · [部署手册](docs/09_DEPLOYMENT.md) |
| L-04 模型模板报错 | `str.format` 把提示中的字面 JSON 花括号当变量，Mock 未触发真实分支 | 使用显式占位替换和契约拼接。覆盖真实适配器构造、供应商拒绝格式和有限修复这些分支 | [实施记录 §14](docs/archive/IMPLEMENTATION_REPORT_2026-12-01.md#14-线上缺陷修复openai-提示词构建-keyerror2026-11-24) · [模型适配测试](backend/tests/test_llm_openai.py) |
| L-05 模型虚构字段 | 云端草稿给 Edge 生成 Schema 未定义的 `properties`，反复修复不能纠正 | 白名单清洗只做明确的非契约元数据清理，结构和引用继续严格验证。批量可渲染和模型语义准确率分别计量 | [实施记录 §15](docs/archive/IMPLEMENTATION_REPORT_2026-12-01.md#15-线上缺陷修复-2llm-幻觉字段清洗2026-11-24) · [适配器](backend/app/llm/adapter.py) |
| L-06 数量和编号 | 多台服务器和设备被合并为单节点。自动全配会把未确认关系当成真实连接 | 按原文明示数量逐台展开，明确对端才创建连接。保持类型未知为 `generic`，编号和重名分批不得盲合并。有歧义时保留待核对，并区分规则恢复和模型输出 | [实施记录 §18](docs/archive/IMPLEMENTATION_REPORT_2026-12-01.md#18-自然语言拓扑中的设备数量) · [数量回归](backend/tests/test_counted_topology.py) |
| L-07 回存和边保真 | 压缩页成功上传后续编失败，另有边语义回读退化或修改后 XML 旧样式遗留 | 保留上传源文件并建立可编辑工作表示，稳定同步边类型、方向和显示。测试覆盖回导后再改、跨组、未知 cell 及未改页字节 | [实施记录 §11](docs/archive/IMPLEMENTATION_REPORT_2026-12-01.md#11-评审修复phase-212026-11-22) · [回导回归](backend/tests/test_phase2_import_patch.py) |
| L-08 图标按实图核对 | Cisco `server_with_router` 带四向路由标记，文字名称不足以识别显示效果。普通服务器需要单机箱 | 默认采用经 Viewer 实测的 `cisco.servers.fileserver`。旧 stencil 仍可选择。以原生图标渲染和归属验证判断外观 | [实施记录 §20](docs/archive/IMPLEMENTATION_REPORT_2026-12-01.md#20-三机房冗余组网模板与草稿图标选择2026-11-26) · [Cisco 主题](renderer/assets/themes/cisco.json) |
| L-09 预览验收 | 选到 `aws4.change_set` 仍只有下载入口。素材详情或附件 HTTP 成功不足以证明选中后可见 | 使用真实图形预览，检查浏览器实际解码，同时核对下载、加载失败和换选恢复 | [实施记录 §21](docs/archive/IMPLEMENTATION_REPORT_2026-12-01.md#21-选图标时直接显示素材预览2026-11-26) · [预览组件](frontend/src/components/Materials.tsx) |
| L-10 原生格式和上下文 | 完整契约同时进入 Prompt 和原生响应格式，4K 历史测试发生截断。供应商的短 Schema 成功也掩盖了长契约兼容差异 | 原生模式只传一份契约，降级时补回 Prompt。保留每次真实请求格式结果和完整固定分母。用业务质量决定默认模式 | [历史模型记录 §23](docs/archive/IMPLEMENTATION_REPORT_2026-12-01.md#23-v13-分阶段实现与验证2026-12-01) · [远程 API 冒烟证据](docs/evidence/v1_3_qwen37_flash_api.json) |
| L-11 旧文档漂移 | 早期手册还写单页拒绝、9 个 Patch 操作和过时测试数，使用期与设计期混杂 | 现行契约由对应权威文档及源码说明。历史计划与过程证据归档，状态要标明验证环境 | [原实测手册与计划索引](docs/archive/README.md) · [现行验证手册](docs/10_VERIFICATION_MANUAL.md) |
| L-12 嵌套组排序 | 对 compound 子布局强制模型顺序曾导致 ELK 抛错 | 普通排序交给 ELK。已明确的同层顺序、同类编号用后置约束，覆盖嵌套组和原端点 | [V1.2 实施决定](docs/archive/12_V1_2_IMPLEMENTATION.md#实施决定) · [布局约束](renderer/src/layout/constraints.ts) |

早期对话和部分部署记录缺失。Portal 的 LLM 设置曾实现并回退，Git 能证明改动与撤回，保留原因待核实。[实现提交](https://github.com/ttonghao-thao/Ai-Diagram/commit/6be2c0f) · [撤回提交](https://github.com/ttonghao-thao/Ai-Diagram/commit/9acf692)
