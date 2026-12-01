# 绘图、XML 与版本续编

## 渲染

- 初次生成使用项目自己的 [ELK 适配](../renderer/src/layout/elkLayout.ts)。网络层级按角色和用户约束安排，布局方向与业务关系分开。新节点可用 [局部插入](../renderer/src/layout/localLayout.ts)，遇冲突时保护已有位置。
- [图标解析](../renderer/src/shapes/resolve.ts) 组合显式素材、偏好、主题与兜底。增量编辑中的手工覆盖来自当前 XML/visual-state。搜索索引、缩略图与来源由 [素材目录说明](../renderer/assets/catalogs/README.md) 维护。
- [线路由](../renderer/src/routing/edgeRouter.ts) 保留直线、手工折点及受保护路径，按设置选择兼容路由或试用本地 libavoid。候选失败时保留兼容结果。密集样例是否改善以实测为准。[验证状态](../CURRENT_STATUS.md)

## 图形表示

- Graph 的 `geometry` 以画布绝对坐标保存。ELK/容器坐标沿父组换算，draw.io 子 cell 写父容器相对坐标，回读反算。边折点和终端锚点各自处理。
- 首次生成输出 UTF-8 未压缩单页 `mxfile`。独立节点、组和边关联稳定的 `n_`、`g_`、`e_` cell。回导保存实际映射。支持普通 `mxCell` 及 `object` / `UserObject` 包装的识别。避免只凭显示名匹配。[Writer](../renderer/src/drawio/xmlWriter.ts) · [映射](../backend/app/importer/model_map.py)
- `fixtures/network.drawio` 是预制格式样本，验收应从 Graph 真正生成文件。原生格式依据见 [draw.io XML 参考](https://www.drawio.com/docs/reference/diagram-generation/)。

## 回导和原始信息保护

单页支持未压缩及 Base64、raw DEFLATE、URI 解码的压缩页。单页压缩上传可保留 `source.drawio`，并保存供续编的规范化版本。多页以选定的 `pageId` 建立工作副本，保存、导出完整文件。目标页保持原压缩方式，改写时保留非目标页源字节。初次选页导入检查页、cell 和合计解压限额。实际入口与限制见 [API 与存储](04_API_AND_STORAGE.md#回导与修改)。

Graph 用于语义计算，编辑后的 XML 和视觉状态用于定位存量对象及用户手工位置与样式。回导保留未知内容，对不安全的修改返回错误。CLI 的 `repair` 用上游修复工具生成新候选文件，支持独立报告。它属于显式操作，正常回导续编由 Python 定向改写完成。[选页](../backend/app/importer/pages.py) · [XML 改写](../backend/app/importer/xml_edit.py) · [修复入口](../renderer/src/drawio/xmlRepair.ts)

## 质量

结构与引用、拓扑、未知对象、锁定位置和手工折点变化可阻断提交。重叠、碰撞、标签与线路指标供人工核对。XSD 为离线验证脚本可选检查项。真实 Desktop 的选中、拖动、保存和回导以 [Windows 验收](10_VERIFICATION_MANUAL.md#windows-desktop-验收) 为准。[质量实现](../renderer/src/quality/check.ts)
