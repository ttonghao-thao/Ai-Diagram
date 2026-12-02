# 验证手册

以下步骤从仓库根目录执行。实际环境、路径证据和未决项见 [状态](../CURRENT_STATUS.md) 和 [实施记录](../IMPLEMENTATION_REPORT.md)。

## 自动化

按 [裸机开发](../README.md#裸机开发) 安装依赖和固定的官方服务。

```bash
.venv/bin/python -m pytest backend/tests -o addopts='' -q
.venv/bin/python scripts/validate_fixtures.py
npm --prefix frontend run build
```

MCP 测试使用实际官方 stdio 进程，覆盖工具发现、工具调用、源格式、路由、暂停进程后的超时和重连、上传和编辑。模型协议的单元测试和版式验收各有独立证据。

## 工作台与真实模型

启动配置真实 OpenAI-compatible 模型的隔离 Studio。以下探针会创建合成图纸和测试版本。工作台验证需要 Playwright 和可执行的 Chromium 或 Chrome。

```bash
.venv/bin/python -m pip install playwright
.venv/bin/python -m playwright install chromium
.venv/bin/python scripts/verify_mcp_workbench.py --base-url http://127.0.0.1:8000
.venv/bin/python scripts/verify_model_corpus.py --base-url http://127.0.0.1:8000 --model "$LLM_MODEL" --output /tmp/model-base.json --artifacts /tmp/model-evidence
.venv/bin/python scripts/verify_model_corpus.py --base-url http://127.0.0.1:8000 --model "$LLM_MODEL" --cases fixtures/acceptance/v1_3_natural_language_complex.json --output /tmp/model-complex.json --artifacts /tmp/model-evidence
.venv/bin/python scripts/verify_professional_drawings.py --base-url http://127.0.0.1:8000 --output /tmp/graph-evidence
curl -fsSL https://viewer.diagrams.net/js/viewer-static.min.js -o /tmp/viewer-static.min.js
PYTHONPATH=backend .venv/bin/python scripts/render_drawing_evidence.py --viewer /tmp/viewer-static.min.js --output /tmp/graph-rendering /tmp/graph-evidence/{enterprise,three-sites,iptv,parallel}.drawio
```

用 `X-Request-Id` 与图纸质量记录核对 `studio.log`。模型基础集保留 30 条生成和 3 条 Patch，复杂集保留 2 条。确认用例保持分母。已确认 Graph 测试绕过模型，并单独验证首次和修正后的原生图纸。Viewer 对合成样例截图，直接读设备、标签和线路的渲染状态，再为文件与图片计算摘要。

## Compose 验证

1. 按 [部署](09_DEPLOYMENT.md) 构建启动，检查 `/health` 中两个官方会话都就绪。
2. 工作台生成网络及业务样例并下载。核对宿主的 SQLite、版本文件、工具日志和访问日志。创建三机房精确布局，核对 28 个节点、5 个分组、48 条连接及原始层级与次序约束。
3. 重建容器并复核原图纸 SHA-256、个人素材与收藏。存量环境先备份，再检查首版下载和续编。
4. 用同一镜像启动一个 `--network none` 的验证容器，在容器内检查 `/health`、生成并下载网络图纸，再转换 Mermaid 时序图。

## Windows Desktop 验收

在实际 Windows 系统及目标 draw.io Desktop 版本执行。记录系统版本、Desktop 版本、文件 SHA-256、分步结果和实屏证据。

1. 从工作台生成网络、业务和多机房图纸，核对原生图标、分组、标签和连线可分别选中。增加源格式转换中需要交付的一类样本。
2. 改名、移动节点、拖动线端点和折点，加入未知原生形状并保存，关闭后再打开。覆盖压缩和未压缩，以及带其他页面的文件。
3. 回导后核对位置、样式、端点、折点和未知对象差异。确认新版本，生成 Patch，再在 Desktop 打开新版本核对效果。
4. 回滚后对比历史 SHA-256，验证原版本及未编辑页仍可取得。记录遇到的字体、第三方 stencil 和样式差异。
