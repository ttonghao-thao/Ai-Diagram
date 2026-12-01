# 素材目录与主题

`drawio-search-index.json` 是本地关键词索引，包含 2,289 个经过筛选的官方原生形状和样式变体。目录记录 Shape ID、绘制样式、尺寸和别名。上游提交、SHA-256 和许可说明在 [manifest.json](manifest.json)。原生样式由 draw.io Desktop 的内置库绘制。

- `network.json` 覆盖 13 个 Cisco Classic 索引项的中文别名、原始 stencil 尺寸及默认外观。
- `device-aliases.json` 将中英文设备名映射到标准子类型、一级 `kind` 和常见网络角色。
- [主题目录](../themes)保存设备映射、线条策略、文字、分组与绘图间距。主题包括 Cisco Classic、Networks、Modern、Telecom 和 Business。
- [预览目录](../previews)中的 13 张 Cisco PNG 和 `catalog.zip` 中的 2,276 张 PNG 覆盖所有内置素材。选图标时从本地 API 读取对应图片，上传的 SVG 使用原文件预览。
- 个人素材保存在现有 SQLite 数据库中。支持 SVG、draw.io `mxlibrary` 与通过 `cellId` 提取的历史节点。组合模板可保留内部结构并导出。合格的单节点素材支持设备默认映射。

从固定上游下载 `shape-search/search-index.json` 后，运行下面的命令重建索引。

```bash
python3 scripts/update_shape_catalog.py /path/to/search-index.json
```

更新目录后，在开发虚拟环境安装 Pillow 和 Playwright，再以清单中固定的 draw.io v32.7.7 源码和本地 Chrome 重建预览包。生成脚本校验输入文件摘要，离线渲染目录中的原生形状。

```bash
python scripts/render_catalog_previews.py --drawio-webapp /path/to/drawio/src/main/webapp \
  --chrome /path/to/chrome
```

维护原有 Cisco 样例时，使用清单中的 v24.7.17 Viewer 和 stencil 重建单独的 PNG。

```bash
python3 scripts/render_classic_previews.py --viewer /path/to/viewer-static.min.js \
  --stencils /path/to/stencils/cisco --chrome /path/to/chrome
```

预览图由 JGraph / draw.io 的原生 stencil 栅格化生成。图形及标识归相应的素材提供方。上游 README 记录 JGraph 提供的图标适用 CC BY 4.0，以及厂商提供的图形可能适用的其他条款。[索引来源](https://github.com/jgraph/drawio-mcp) · [图形来源及条款](https://github.com/jgraph/drawio/blob/v32.7.7/README.md)
