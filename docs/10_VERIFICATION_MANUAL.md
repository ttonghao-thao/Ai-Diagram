# 验证手册

本文件维护执行方法。各次实际运行和当前未通过项见 [当前状态](../CURRENT_STATUS.md)。原始场景和编号在 [Phase 0–2 用例清单](archive/06_TEST_ACCEPTANCE.md)、[V1.2 用例](archive/12_V1_2_IMPLEMENTATION.md) 和 [V1.3 建议门槛](archive/13_V1_3_OPTIMIZATION_PLAN.md#91-建议质量门槛非实测)。

## 自动化与路由

先按 [本地启动](../README.md#本地启动) 安装依赖。从仓库根目录执行。

```bash
.venv/bin/python scripts/validate_fixtures.py
npm --prefix renderer test
.venv/bin/python -m pytest backend/tests -o addopts='' -q
npm --prefix frontend run build
.venv/bin/python scripts/benchmark_v1_3_routing.py --xsd --output /tmp/v1_3_routing.json
(cd renderer/vendor/drawio-mcp && shasum -a 256 -c SHA256SUMS)
```

`--xsd` 依赖 `xmllint`。断网验证需隔离进程或容器网络。路由对照用同一 Graph，分别检查三种引擎的节点几何、cell ID、分组、端点、受保护路径与质量指标。

## 真实模型

通过 [部署配置](09_DEPLOYMENT.md#3-环境变量) 将 `LLM_ENABLED=true`、`LLM_PROVIDER=openai` 和真实服务信息注入环境。基础集含 30 条生成、3 条 Patch，复杂集单独计 2 条生成。基础集和复杂集均需保留失败样本。使用下面命令跑带原文复核的路径。

```bash
.venv/bin/python scripts/verify_v1_2_model.py --review-draft --output /tmp/model-base.json
.venv/bin/python scripts/verify_v1_2_model.py --review-draft --cases fixtures/acceptance/v1_3_natural_language_complex.json --output /tmp/model-complex.json
```

评估节点名称和类型、边端点和类型、未请求的物理边、确认状态和渲染。素材非兜底覆盖率需补人工标注才能用于明确图标准确率。Patch 基础集只验证标准操作和 Graph 预览，另用实际 REST 预览、应用、导出并核对历史哈希。原生 `json_schema` 和兼容模式分别记录供应商 HTTP 结果。

## Windows Desktop 验收

在真实 Windows 和用户实际 draw.io Desktop 版本执行。归档的浏览器、程序模拟回存和容器结果可供对照。

1. 从网络与业务 Graph 生成两张图并记录 SHA-256。使用 Desktop 确认节点、分组、文字和连线可以独立编辑，原生图标、标签和线策略正常。增加 [多组多主题样例](../out/v1_2_network.drawio)及一份多页文件。
2. 改节点名、位置、缩放、线端点与手工折点，保存、重新打开。分别覆盖压缩和普通文件。上传后检查回导差异、警告和明确的目标页，再提交为 `desktop_import`。
3. 从工作台预览并确认局部 Patch，下载并用 Desktop 再打开。核对旧对象位置、未知 cell、非目标页、手工折点和源文件。通过版本页回滚，校验新版内容和被引用历史版本的哈希相同。
4. 记录日期、Windows / Desktop 版本、输入输出哈希、分步 PASS / FAIL / BLOCKED、截图和缺陷。任一人工场景缺证据时保持对应验收项未通过。

## 部署验证

按 [部署手册](09_DEPLOYMENT.md)执行。区分本机进程、隔离 Docker 和目标服务。实际生成下载一份样例，在宿主核对版本、SQLite 与日志，重启后验证历史文件摘要。迁移验收需使用保留的源卷验证复制和回退。
