#!/usr/bin/env python3
"""Browser acceptance against an isolated Studio with a real text model and official MCP."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

from playwright.sync_api import sync_playwright


def verify(base: str, executable: str | None) -> dict:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=executable, headless=True)
        page = browser.new_page(accept_downloads=True)
        requests = {}
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))

        def record(response):
            path = urlsplit(response.url).path
            if response.status == 200 and path.startswith("/api/v1/"):
                requests[response.request.method + " " + path] = response.headers.get("x-request-id")

        page.on("response", record)
        page.goto(base)
        page.get_by_text("drawio-mcp 可用", exact=False).wait_for()
        page.get_by_label("绘图需求").fill("一台核心交换机连接一台服务器。")
        page.locator("label").filter(has_text="绘图主题").locator("select").select_option("cisco")
        page.get_by_role("button", name="生成 .drawio", exact=True).click()
        export = page.get_by_role("link", name="下载 .drawio")
        export.wait_for(timeout=130_000)
        path = export.get_attribute("href")
        diagram_id = path.split("/")[4]
        with page.expect_download() as first:
            export.click()
        v1 = Path(first.value.path()).read_bytes()
        model = ET.fromstring(v1)
        vertices = model.findall('.//mxCell[@vertex="1"]')
        edges = model.findall('.//mxCell[@edge="1"]')
        assert len(vertices) == 2 and len(edges) == 1
        assert all("mxgraph.cisco" in node.attrib["style"] for node in vertices)
        assert "edgeStyle=orthogonalEdgeStyle" in edges[0].attrib["style"]
        ids = {node.attrib["id"] for node in vertices}
        assert {edges[0].attrib["source"], edges[0].attrib["target"]} == ids
        edited = vertices[0].find("mxGeometry")
        edited.set("x", str(float(edited.get("x")) + 27))
        edited.set("y", str(float(edited.get("y")) + 22))

        page.get_by_role("button", name="导入回导").click()
        page.locator("main select").select_option(diagram_id)
        page.locator("input[type=file]").set_input_files({
            "name": "edited.drawio", "mimeType": "application/xml", "buffer": ET.tostring(model),
        })
        page.get_by_role("button", name="上传并预览差异").click()
        page.get_by_role("button", name="确认导入为新版本 v2").click()
        page.get_by_text("已提交为 v2", exact=False).wait_for()
        api = f"{base.rstrip('/')}/api/v1/diagrams/{diagram_id}"
        previous = page.request.get(api).json()["data"]["graph"]
        patch = {"patch": {"baseVersion": 2, "operations": [
            {"op": "update_node", "id": previous["nodes"][0]["id"], "changes": {"label": "核心设备（复核）"}},
        ]}}
        preview = page.request.post(api + "/patch/preview", data=patch)
        assert preview.ok, preview.text()
        patch_trace = preview.headers["x-request-id"]
        token = preview.json()["data"]["confirmationToken"]
        saved = page.request.post(api + "/patch/apply", data={"baseVersion": 2, "confirmationToken": token})
        assert saved.ok and saved.json()["data"]["version"]["version"] == 3
        v3 = page.request.get(api + "/export/drawio").body()
        final = ET.fromstring(v3)
        final_vertex = final.find(f'.//mxCell[@id="{vertices[0].get("id")}"]/mxGeometry')
        assert final_vertex.attrib == edited.attrib and "核心设备（复核）".encode() in v3
        assert page.request.get(api + "/export/drawio?version=1").body() == v1

        page.get_by_role("button", name="素材", exact=True).click()
        page.get_by_role("searchbox", name="素材搜索").fill("aws4.change_set")
        page.get_by_role("button", name="搜索", exact=True).click()
        page.get_by_role("row").filter(has_text="aws4.change_set").get_by_role("button").click()
        preview_image = page.locator("aside img")
        preview_image.wait_for()
        page.wait_for_function("document.querySelector('aside img')?.naturalWidth > 0")
        pixels = preview_image.evaluate("image => [image.naturalWidth, image.naturalHeight]")

        page.get_by_role("button", name="源格式转换").click()
        page.get_by_label("绘图源内容").fill("sequenceDiagram\n participant A\n participant B\n A->>B: Ping")
        with page.expect_download() as native:
            page.get_by_role("button", name="转换并下载 .drawio").click()
        converted = Path(native.value.path()).read_bytes()
        assert ET.fromstring(converted).tag == "mxfile" and b"Ping" in converted
        assert not errors, errors
        browser.close()
    return {"requests": requests, "patchPreviewRequestId": patch_trace, "versions": [1, 2, 3],
            "nodes": len(vertices), "edges": len(edges), "thumbnailPixels": pixels,
            "originalSha256": hashlib.sha256(v1).hexdigest(), "finalSha256": hashlib.sha256(v3).hexdigest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--browser", help="Chromium executable path. Default uses Playwright's installed Chromium.")
    args = parser.parse_args()
    print(json.dumps(verify(args.base_url, args.browser), ensure_ascii=False, indent=2))
