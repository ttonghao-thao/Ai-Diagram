"""Exercise the two real official stdio processes from the product API."""
from __future__ import annotations

import hashlib
import logging
import os
import signal
import subprocess
import time
from xml.etree import ElementTree as ET

from fastapi.testclient import TestClient

from app.config import REPO_ROOT
from app.importer.model_map import graph_from_cells
from app.importer.xml_parser import parse_drawio_bytes
from app.main import create_app
from app.services import materials
from conftest import load_fixture, make_settings


def test_product_request_ids_trace_real_tools(app_client, caplog):
    client, _ = app_client
    caplog.set_level(logging.INFO, logger="app.services.mcp")
    assert client.get("/health").json()["drawioMcp"] == {
        "tool": {"ready": True, "version": "1.13.1", "transport": "stdio"},
        "app": {"ready": True, "version": "1.11.0", "transport": "stdio"},
    }
    app = client.app
    app.state.settings.llm_enabled = True
    response = client.post("/api/v1/diagrams/parse", json={"text": "一台核心交换机连接三台服务器"})
    assert response.status_code == 200, response.text
    graph = response.json()["data"]["graph"]
    assert graph["diagramType"] == "network_topology"
    result = client.post("/api/v1/diagrams", json=graph)
    assert result.status_code == 200, result.text
    trace = result.headers["X-Request-Id"]
    logs = [record.message for record in caplog.records if f"request_id={trace}" in record.message]
    assert any("tool=search_shapes" in log for log in logs)
    assert any("tool=open_drawio_xml operation=elk result=ok" in log for log in logs)
    assert not any("tool=open_drawio_xml operation=libavoid" in log for log in logs)
    report = result.json()["data"]["quality"]
    assert report["jobId"] == trace and report["toolCalls"][-1]["operation"] == "elk"
    assert all(len(call[key]) == 64 for call in report["toolCalls"] for key in ("inputSha256", "outputSha256"))
    path = f'/api/v1/diagrams/{graph["diagramId"]}/export/drawio'
    file = client.get(path)
    assert hashlib.sha256(file.content).hexdigest() == file.headers["X-Content-SHA256"]
    assert len(ET.fromstring(file.content).findall('.//mxCell[@edge="1"]')) == 3
    assert b"mxgraph.cisco" in file.content


def test_real_official_source_formats(app_client, caplog):
    client, _ = app_client
    caplog.set_level(logging.INFO, logger="app.services.mcp")
    base = "/api/v1/drawio"
    for format_ in ("xml", "mermaid"):
        result = client.get(f"{base}/reference/{format_}")
        assert result.status_code == 200 and len(result.json()["data"]["reference"]) > 1000
        assert f"request_id={result.headers['X-Request-Id']} server=tool tool=get_drawio_reference" in caplog.text
    cases = load_fixture("acceptance/v1_3_strategy_cases.json")
    for case in cases:
        if case["id"] == "er":
            rejected = client.post(f"{base}/convert", json={"format": case["format"], "source": case["source"]})
            assert rejected.status_code == 415
            case = case | {"format": "mermaid", "source": (
                "erDiagram\n Author ||--o{ Book : writes\n Author {\n int author_id PK\n string author_name\n }\n"
                " Book {\n int book_id PK\n int author_id FK\n string title\n }"
            )}
        result = client.post(f"{base}/convert", json={"format": case["format"], "source": case["source"]})
        assert result.status_code == 200, (case["id"], result.text)
        assert result.headers["Content-Disposition"].endswith('"diagram.drawio"')
        root = ET.fromstring(result.content)
        assert root.tag == "mxfile" and root.findall('.//mxCell[@vertex="1"]')
        assert all(term.encode() in result.content for term in case["terms"])
        tool = "create_semantic_diagram" if case["format"] == "semantic" else "create_diagram"
        assert f"request_id={result.headers['X-Request-Id']} server=app tool={tool}" in caplog.text
    csv = client.post(f"{base}/convert", json={"format": "csv", "source": "# label: %name%\nname\nAlpha\nBeta"})
    assert csv.status_code == 200 and b"Alpha" in csv.content and b"Beta" in csv.content
    assert f"request_id={csv.headers['X-Request-Id']} server=tool tool=open_drawio_csv" in caplog.text
    mermaid = client.post(f"{base}/convert", json={
        "format": "mermaid", "source": "flowchart LR\n A[Start] --> B[End]", "layout": True,
    })
    assert mermaid.status_code == 200, mermaid.text
    trace = mermaid.headers["X-Request-Id"]
    assert f"request_id={trace} server=tool tool=open_drawio_mermaid" in caplog.text
    assert f"request_id={trace} server=tool tool=open_drawio_xml operation=elk" in caplog.text
    result = client.post(f"{base}/convert", json={"format": "mermaid", "source": "flowchart TD\n A -->"})
    assert result.status_code == 502
    assert f"request_id={result.headers['X-Request-Id']} server=app tool=create_diagram" in caplog.text
    assert "result=RENDERER_FAILED" in caplog.text
    browser_only = client.post(f"{base}/convert", json={"format": "mermaid", "source": "pie\n\"One\": 2"})
    assert browser_only.status_code == 415
    bad_xml = '<!DOCTYPE mxGraphModel><mxGraphModel><root/></mxGraphModel>'
    assert client.post(f"{base}/convert", json={"format": "xml", "source": bad_xml}).status_code == 400


def _tool_pid(path) -> int:
    processes = subprocess.check_output(["ps", "-ax", "-o", "pid=", "-o", "command="], text=True).splitlines()
    hit = [int(line.split(maxsplit=1)[0]) for line in processes
           if f"--allow-fs-write={path}" in line and "/mcp-tool-server/src/index.js" in line]
    assert len(hit) == 1
    return hit[0]


def test_real_tool_timeout_and_reconnect(tmp_path):
    app = create_app(make_settings(tmp_path, mcp_timeout_seconds=1))
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        child = _tool_pid(app.state.mcp.work)
        graph = load_fixture("network.graph.json")
        os.kill(child, signal.SIGSTOP)
        try:
            timed_out = client.post("/api/v1/diagrams", json=graph)
            assert timed_out.status_code == 504, timed_out.text
            assert client.get("/health").status_code == 503
            rejected = client.post("/api/v1/diagrams", json=graph)
            assert rejected.status_code == 503 and rejected.json()["error"]["code"] == "RENDERER_UNAVAILABLE"
            assert app.state.db.get_diagram(graph["diagramId"]) is None
        finally:
            try:
                os.kill(child, signal.SIGCONT)
            except ProcessLookupError:
                pass
        deadline = time.monotonic() + 8
        while client.get("/health").status_code != 200 and time.monotonic() < deadline:
            time.sleep(.1)
        assert client.get("/health").status_code == 200
        assert _tool_pid(app.state.mcp.work) != child
        recovered = client.post("/api/v1/diagrams", json=graph)
        assert recovered.status_code == 200, recovered.text


def test_required_installation_and_health_gate(tmp_path):
    app = create_app(make_settings(tmp_path, drawio_mcp_root=tmp_path / "missing"))
    with TestClient(app) as client:
        assert client.get("/health").status_code == 503
        status = client.get("/api/v1/health")
        assert status.status_code == 503 and status.json()["data"]["rendererAvailable"] is False
        assert client.post("/api/v1/diagrams", json=load_fixture("network.graph.json")).status_code == 503
        assert client.get("/api/v1/diagrams").json()["data"]["diagrams"] == []


def test_theme_loader_ignores_macos_copy_metadata(tmp_path, monkeypatch):
    themes = tmp_path / "themes"
    themes.mkdir()
    (themes / "business.json").write_text('{"id":"business"}')
    (themes / "._business.json").write_bytes(b"\x00\x05\x16\x07\xa3")
    monkeypatch.setattr(materials, "ASSETS", tmp_path)
    materials.theme_catalog.cache_clear()
    try:
        assert list(materials.theme_catalog()) == ["business"]
    finally:
        materials.theme_catalog.cache_clear()


def test_preexisting_pretty_printed_page_can_be_edited(app_client):
    client, app = app_client
    original = (REPO_ROOT / "fixtures/network.drawio").read_bytes()
    imported = graph_from_cells(parse_drawio_bytes(original), "prior", "Prior", "network_topology")
    app.state.version_store.commit_new_version(
        diagram_id="prior", diagram_name="Prior", diagram_type="network_topology",
        graph=imported.graph.model_dump(exclude_none=True), drawio_bytes=original, origin="initial",
        manifest_extra={"cellMapping": imported.graph_id_to_cell}, expected_base_version=0,
    )
    path = "/api/v1/diagrams/prior"
    preview = client.post(path + "/patch/preview", json={"patch": {"baseVersion": 1, "operations": [
        {"op": "update_node", "id": imported.graph.nodes[0].id, "changes": {"label": "历史图纸续编"}},
    ]}})
    assert preview.status_code == 200, preview.text
    commit = client.post(path + "/patch/apply", json={
        "baseVersion": 1, "confirmationToken": preview.json()["data"]["confirmationToken"],
    })
    assert commit.status_code == 200
    assert client.get(path + "/export/drawio?version=1").content == original
    assert "历史图纸续编".encode() in client.get(path + "/export/drawio?version=2").content
