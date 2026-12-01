# 自定义 SVG 图标

主题、形状索引和预览维护见 [素材目录](../catalogs/README.md)，解析优先级见 [draw.io 适配](../../../docs/03_DRAWIO_ADAPTER.md)。

1. 将合规 SVG 放在此目录或 `ICONS_DIR`。CLI 可用 `--icons-dir <目录>`。
2. 文件名用 `<deviceType>.svg` 为设备别名指定图标，或用 `<kind>.svg` 覆盖该一级类型。重新生成图纸。
3. `examples/` 内的项目自绘 SVG 不会递归加载。需要使用时复制所需文件到配置的根目录。

将第三方图形纳入目录前需核对对应条款和署名。SVG 会经过内容与尺寸限制，嵌入时对 data URI 百分号编码以保留 XML style 的分号边界。[SVG 校验与编码](../../src/shapes/svg.ts)
