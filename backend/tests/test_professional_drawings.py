from __future__ import annotations

from collections import Counter
from hashlib import sha256
from xml.etree import ElementTree as ET

from app.importer.model_map import parse_style
from app.llm.draft_review import review_draft
from app.schemas.graph import GraphDocument


def graph(nodes=(), edges=(), **layout):
    return {"schemaVersion": "1.1", "diagramId": "v2_example", "name": "V2 verification",
            "diagramType": "network_topology", "nodes": list(nodes), "groups": [], "edges": list(edges),
            "layout": {"algorithm": "layered", "direction": "DOWN", "preserveManualPositions": True, **layout}}


def test_explicit_quantifiers_and_parallel_paths_keep_multiplicity():
    draft = GraphDocument.model_validate(graph())
    state = review_draft("三台服务器。每台服务器分别连接 A/B。A 和 B 通过双链路连接。", draft)
    assert state == "explicit_clauses"
    assert len(draft.nodes) == 5 and len(draft.edges) == 8 and not draft.warnings
    kinds = {node.id: node.kind for node in draft.nodes}
    assert Counter(kinds[edge.source] for edge in draft.edges) == {"server": 6, "generic": 2}
    assert all(edge.kind == "physical" and edge.direction == "undirected" for edge in draft.edges)


def test_explicitly_aggregated_device_stays_single():
    draft = GraphDocument.model_validate(graph())
    assert review_draft("服务器组（3台）聚合显示。", draft) == "explicit_clauses"
    assert len(draft.nodes) == 1 and not draft.edges
    assert draft.nodes[0].properties["quantity"] == 3
    assert draft.nodes[0].properties["displayMode"] == "aggregate"


def test_same_name_draft_is_reconciled_only_for_exact_assertions():
    nodes = [{"id": "ap_1", "label": "无线接入点", "kind": "generic"},
             {"id": "ap_2", "label": "无线接入点", "kind": "generic"},
             {"id": "switch", "label": "接入交换机", "kind": "switch"}]
    draft = GraphDocument.model_validate(graph(nodes))
    assert review_draft("接入区包含无线接入点和接入交换机。接入交换机连接无线接入点。", draft) == "explicit_clauses"
    assert [node.id for node in draft.nodes] == ["ap_1", "switch"] and len(draft.edges) == 1
    assert len(draft.groups) == 1 and all(node.groupId == draft.groups[0].id for node in draft.nodes)


def test_parallel_native_metadata_and_explicit_straight_line(app_client):
    client, _ = app_client
    node_a = {"id": "a", "label": "同名", "kind": "switch", "geometry": {"x": 50, "y": 50, "width": 80, "height": 80}}
    node_b = {"id": "b", "label": "同名", "kind": "switch", "geometry": {"x": 310, "y": 50, "width": 80, "height": 80}}
    edges = [{"id": f"fiber_{i}", "source": "a", "target": "b", "kind": "physical", "direction": "undirected",
              "label": f"线 {i}", "bandwidth": f"{i} Gbps", "sourcePort": f"Gi 0/{i}"} for i in (1, 2)]
    drawing = graph([node_a, node_b], edges, algorithm="manual") | {"appearance": {"edgeRouting": "straight"}}
    result = client.post("/api/v1/diagrams", json=drawing)
    assert result.status_code == 200, result.text
    report = result.json()["data"]["quality"]
    assert [trace["operation"] for trace in report["toolCalls"] if trace["tool"] == "open_drawio_xml"] == ["default"]
    endpoint = "/api/v1/diagrams/v2_example"
    xml = client.get(endpoint + "/export/drawio").content
    assert sha256(xml).hexdigest() == report["artifactHash"]
    native = ET.fromstring(xml).findall('.//mxCell[@edge="1"]')
    styles = [parse_style(cell.get("style")) for cell in native]
    assert all(style["edgeStyle"] == style["endArrow"] == "none" for style in styles)
    assert len({style["exitY"] for style in styles}) == 2
    assert all(cell.find("mxGeometry/Array") is None for cell in native)
    imported = client.post(endpoint + "/import/preview", files={"file": ("x.drawio", xml)}, data={"baseVersion": 1})
    assert imported.status_code == 200, imported.text
    version = client.post(endpoint + "/import/commit", json={"baseVersion": 1,
                          "confirmationToken": imported.json()["data"]["confirmationToken"]})
    assert version.status_code == 200, version.text
    saved = client.get(endpoint).json()["data"]["graph"]
    assert [(item["sourcePort"], item["bandwidth"]) for item in saved["edges"]] == [("Gi 0/1", "1 Gbps"), ("Gi 0/2", "2 Gbps")]
    change = client.post(endpoint + "/patch/preview", json={"patch": {"baseVersion": 2, "operations": [
        {"op": "update_edge", "id": "fiber_1", "changes": {"sourcePort": "Gi 0/3", "bandwidth": "40 Gbps"}},
    ]}})
    assert change.status_code == 200, change.text
    data = change.json()["data"]
    assert data["diff"]["edgeAttributesChanged"][0]["changes"]["bandwidth"]["to"] == "40 Gbps"
    applied = client.post(endpoint + "/patch/apply", json={"baseVersion": 2, "confirmationToken": data["confirmationToken"]})
    assert applied.status_code == 200, applied.text
    updated = client.get(endpoint + "/export/drawio").content
    assert b"aiSourcePort=Gi%200%2F3" in updated and b"aiBandwidth=40%20Gbps" in updated


def test_visual_candidate_confirmation_publishes_exact_bytes_once(app_client):
    client, app = app_client
    geo = {"x": 50, "y": 50, "width": 80, "height": 80}
    payload = graph([{"id": ident, "label": ident, "kind": "server", "geometry": geo} for ident in ("a", "b")], algorithm="manual")
    response = client.post("/api/v1/diagrams", json=payload)
    assert response.status_code == 422 and response.json()["error"]["code"] == "VISUAL_CONFIRMATION_REQUIRED"
    candidate = response.json()["error"]["details"]
    assert candidate["quality"]["status"] == "NEEDS_CONFIRMATION"
    assert app.state.db.get_diagram(payload["diagramId"]) is None
    body = {key: candidate[key] for key in ("diagramId", "confirmationToken")}
    preview = client.post("/api/v1/diagrams/create/preview", json=body)
    confirmed = client.post("/api/v1/diagrams/create/confirm", json=body)
    assert confirmed.status_code == 200, confirmed.text
    exported = client.get("/api/v1/diagrams/v2_example/export/drawio")
    assert preview.content == exported.content
    assert confirmed.json()["data"]["quality"]["visualWarningsAccepted"] is True
    assert client.post("/api/v1/diagrams/create/confirm", json=body).status_code == 422
