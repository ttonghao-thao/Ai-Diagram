"""V1.3 opt-in engines exercised through the existing REST workflow."""
from xml.etree import ElementTree as ET

import pytest
import httpx
from fastapi.testclient import TestClient

from app.importer.pages import select_page
from app.importer.xml_parser import compress_diagram_content
from app.llm.adapter import OpenAICompatibleAdapter
from app.main import create_app
from conftest import load_fixture, make_settings


def test_official_shape_search_keeps_catalog_ids_and_filters(tmp_path):
    app = create_app(make_settings(tmp_path, shape_search_engine="official"))
    with TestClient(app) as client:
        def search(**params):
            result = client.get("/api/v1/shapes/search", params=params)
            assert result.status_code == 200
            return result.json()["data"]

        expected = "aws4.change_set"
        assert search(q=expected)["items"][0]["id"] == expected
        result = search(q="aws change sets", library="aws4", limit=1)
        assert result["items"][0]["id"] == expected
        next_page = search(q="aws change sets", library="aws4", limit=1, offset=1)
        assert next_page["total"] == result["total"]
        assert expected not in [row["id"] for row in next_page["items"]]
        assert "cisco.misc.route_switch_processor" in [
            row["id"] for row in search(q="核心交换机")["items"]
        ]
        assert search(q="firewal")["total"] > 0
        assert client.put("/api/v1/preferences/shapes", json={"favorites": [expected]}).status_code == 200
        assert [row["id"] for row in search(q="aws change sets", favorite=True)["items"]] == [expected]
        assert client.get(f"/api/v1/shapes/{expected}").json()["data"]["id"] == expected


def test_selected_compressed_page_roundtrip_preserves_other_page_bytes(tmp_path):
    app = create_app(make_settings(tmp_path))
    with TestClient(app) as client:
        graph = load_fixture("network.graph.json")
        base = f'/api/v1/diagrams/{graph["diagramId"]}'
        assert client.post("/api/v1/diagrams", json=graph).status_code == 200
        first = client.get(base + "/export/drawio").content
        model = ET.fromstring(first).find("diagram/mxGraphModel")
        sibling = b"<diagram id='sibling' name='reference'><mxGraphModel><root><!-- keep bytes -->" \
                  b"<mxCell id='0'/><mxCell id='1' parent='0'/></root></mxGraphModel></diagram>"
        body = (b'<mxfile compressed="true">' + sibling + b'\n<diagram id="target" name="network">' +
                compress_diagram_content(ET.tostring(model, encoding="unicode")).encode() + b'</diagram></mxfile>')

        def preview(xml, version, page_id=None):
            form = {"baseVersion": str(version)}
            if page_id is not None:
                form["pageId"] = page_id
            return client.post(base + "/import/preview", files={"file": ("multi.drawio", xml)}, data=form)

        assert preview(body, 1).json()["error"]["code"] == "DRAWIO_UNSUPPORTED_CONTENT"
        imported = preview(body, 1, "target")
        assert imported.status_code == 200, imported.text
        data = imported.json()["data"]
        assert data["pageId"] == "target"
        assert client.post(base + "/import/commit", json={
            "baseVersion": 1, "confirmationToken": data["confirmationToken"],
        }).status_code == 200
        assert client.get(base + "/export/drawio").content == body
        assert preview(body.replace(b"keep bytes", b"other edit"), 2).json()["error"]["code"] == "DRAWIO_UNSUPPORTED_CONTENT"
        patch = client.post(base + "/patch/preview", json={"patch": {"baseVersion": 2, "operations": [
            {"op": "update_node", "id": "core_switch", "changes": {"label": "核心交换机已更新"}},
        ]}})
        assert patch.status_code == 200, patch.text
        committed = client.post(base + "/patch/apply", json={
            "baseVersion": 2, "confirmationToken": patch.json()["data"]["confirmationToken"],
        })
        assert committed.status_code == 200, committed.text
        updated = client.get(base + "/export/drawio").content
        assert sibling in updated
        selected = select_page(updated, "target")
        assert selected.compressed and "核心交换机已更新".encode() in selected.xml
        assert client.post(base + "/quality", json={"version": 3}).json()["data"]["quality"]["ok"]
        assert preview(updated, 3).status_code == 200
        rolled_back = client.post(base + "/rollback", json={"baseVersion": 3, "targetVersion": 2})
        assert rolled_back.status_code == 200, rolled_back.text
        assert client.get(base + "/export/drawio").content == body


def test_auto_routing_clears_obstacles_and_preserves_fixed_geometry(tmp_path):
    graph = load_fixture("acceptance/v1_3_routing_obstacles.graph.json")
    base = f'/api/v1/diagrams/{graph["diagramId"]}'
    reports, cells = {}, {}
    for engine in ("legacy", "auto"):
        app = create_app(make_settings(tmp_path / engine, routing_engine=engine))
        with TestClient(app) as client:
            response = client.post("/api/v1/diagrams", json=graph)
            assert response.status_code == 200, response.text
            reports[engine] = client.post(base + "/quality").json()["data"]["quality"]
            model = ET.fromstring(client.get(base + "/export/drawio").content)
            cells[engine] = {cell.get("id"): cell for cell in model.findall("diagram/mxGraphModel/root/mxCell")}
            if engine == "auto":
                patch = client.post(base + "/patch/preview", json={"patch": {"baseVersion": 1, "operations": [
                    {"op": "update_node", "id": "start", "changes": {"label": "入口改名"}},
                ]}})
                assert patch.status_code == 200, patch.text
                assert patch.json()["data"]["quality"]["routing"]["attempted"] == 0
    assert reports["legacy"]["routingQuality"]["deviceOrLabelCollisions"] == 2
    assert reports["auto"]["routingQuality"]["deviceOrLabelCollisions"] == 0
    assert reports["auto"]["routing"]["engine"] == "libavoid"
    assert reports["auto"]["routing"]["accepted"] == 1
    for node in graph["nodes"]:
        id_ = "n_" + node["id"]
        assert ET.tostring(cells["legacy"][id_]) == ET.tostring(cells["auto"][id_])
    assert ET.tostring(cells["legacy"]["e_protected"]) == ET.tostring(cells["auto"]["e_protected"])
    for attr in ("source", "target"):
        assert cells["legacy"]["e_route"].get(attr) == cells["auto"]["e_route"].get(attr)


def test_restricted_patch_intents_reject_topology_changes_and_unlocking(app_client):
    client, _ = app_client
    graph = load_fixture("network.graph.json")
    assert client.post("/api/v1/diagrams", json=graph).status_code == 200
    url = f'/api/v1/diagrams/{graph["diagramId"]}/patch/preview'

    def preview(intent, op, id_, **changes):
        return client.post(url, json={"intent": intent, "patch": {"baseVersion": 1, "operations": [
            {"op": op, "id": id_, "changes": changes},
        ]}})

    restyle = preview("restyle", "update_theme", graph["diagramId"], themeId="networks")
    assert restyle.status_code == 200, restyle.text
    assert preview("restyle", "update_edge", "wan_to_fw", target="core_switch").status_code == 400
    assert preview("relayout", "update_layout", graph["diagramId"], preserveManualPositions=False).status_code == 400
    layout = preview("relayout", "update_layout", graph["diagramId"], direction="RIGHT")
    assert layout.status_code == 200, layout.text


@pytest.mark.asyncio
async def test_json_schema_negotiation_uses_existing_json_fallback(monkeypatch):
    import json

    calls = []
    original_client = httpx.AsyncClient
    graph = load_fixture("network.graph.json")

    def transport(request):
        payload = json.loads(request.content)
        chosen = payload.get("response_format")
        calls.append((chosen, payload["messages"][0]["content"]))
        if len(calls) < 3:
            return httpx.Response(422 if len(calls) == 1 else 400)
        truncated = len(calls) == 3
        return httpx.Response(200, json={
            "choices": [{"message": {"content": "{" if truncated else json.dumps(graph)},
                         "finish_reason": "length" if truncated else "stop"}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30},
        })

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: original_client(transport=httpx.MockTransport(transport), **kw))
    adapter = OpenAICompatibleAdapter("http://127.0.0.1:9999/v1", "", "fake", response_format="json_schema")
    draft = await adapter.parse_graph("示例", "network_topology")
    assert draft.diagramId == graph["diagramId"]
    assert calls[0][0]["json_schema"]["name"] == "graph_document"
    assert calls[0][0]["json_schema"]["schema"]["title"] == "GraphDocument 1.0 / 1.1"
    assert '"$defs"' not in calls[0][1]
    assert '"$defs"' in calls[1][1] == calls[2][1]
    assert [call[0] for call in calls[1:3]] == [{"type": "json_object"}, None]
    assert calls[3][0]["type"] == "json_schema"
    assert adapter.tokens["total_tokens"] == 60
