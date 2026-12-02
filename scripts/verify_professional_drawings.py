"""Exercise synthetic confirmed graphs and official source conversion through Studio."""
from __future__ import annotations

import argparse
import hashlib
import json
import time
import re
from pathlib import Path
from uuid import uuid4
from xml.etree import ElementTree as ET

import httpx

from verify_model_corpus import BASE_CASES, ROOT


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def graph(title, nodes, edges, *, algorithm="layered", template=None, theme=None, diagram_type="network_topology"):
    return {"schemaVersion": "1.1", "name": title, "diagramType": diagram_type, "nodes": nodes, "groups": [], "edges": edges,
            "layout": {"algorithm": algorithm, "direction": "DOWN", "preserveManualPositions": True,
                       **({"templateId": template} if template else {})},
            **({"appearance": {"themeId": theme}} if theme else {})}


def node(identifier, label, kind, role=None):
    return {"id": identifier, "label": label, "kind": kind, **({"properties": {"networkRole": role}} if role else {})}


def edge(identifier, source, target, kind="physical", **kwargs):
    return {"id": identifier, "source": source, "target": target, "kind": kind,
            "direction": "undirected" if kind == "physical" else "forward", **kwargs}


def confirmed_truth(case):
    identifiers = {name: f"device_{i}" for i, (name, _) in enumerate(case["nodes"], 1)}
    payload = graph(case["id"], [node(identifiers[name], name, kind) for name, kind in case["nodes"]],
                    [edge(f"link_{i}", identifiers[a], identifiers[b], kind)
                     for i, (a, b, kind) in enumerate(case["edges"], 1)], diagram_type=case["diagramType"])
    return payload


def representatives():
    fixtures = ROOT / "fixtures"
    for name, filename in {
        "network": "network.graph.json", "business": "business.graph.json", "enterprise": "templates/enterprise_network.graph.json",
        "three-sites": "templates/multi_site_network.graph.json", "ordered-servers": "v1_2_network.graph.json",
        "obstacles": "acceptance/v1_3_routing_obstacles.graph.json",
    }.items():
        yield name, read(fixtures / filename)

    nodes = [node("core", "核心交换机", "switch", "core")] + [node(f"server_{i}", f"服务器 {i}", "server") for i in (1, 2, 3)]
    links = [edge(f"core_{i}", "core", f"server_{i}") for i in (1, 2, 3)]
    yield "radial", graph("单核心环形放射", nodes, links, algorithm="star", template="radial")
    yield "fanout", graph("单核心三服务器", nodes, links, algorithm="star", template="fanout")

    nodes = [node(f"core_{side}", f"核心交换机 {side.upper()}", "switch", "core") for side in ("a", "b")] + [
        node(f"access_{side}", f"接入交换机 {side.upper()}", "switch", "access") for side in ("a", "b")]
    links = [edge(f"link_{i}", f"core_{source}", f"access_{target}")
             for i, (source, target) in enumerate((("a", "a"), ("a", "b"), ("b", "a"), ("b", "b")), 1)]
    yield "dual-core", graph("双核心双接入", nodes, links, template="dual-core")

    nodes = [node("source", "外部内容系统", "service", "external"), node("primary", "主业务平台", "service", "primary"),
             node("backup", "备业务平台", "service", "backup"), node("city_a", "地市 A", "service", "city"),
             node("city_b", "地市 B", "service", "city"), node("terminal", "IPTV 终端", "client", "terminal")]
    links = [edge("ingress", "source", "primary", "dataflow"), edge("sync", "primary", "backup", "control"),
             edge("stream_a", "backup", "city_a", "dataflow"), edge("stream_b", "backup", "city_b", "dataflow"),
             edge("play", "city_a", "terminal", "dataflow")]
    yield "iptv", graph("IPTV 主备业务架构", nodes, links, template="iptv", theme="telecom", diagram_type="business_architecture")

    nodes = [node("core", "核心交换机", "switch"), node("server", "存储服务器", "server")]
    for i, item in enumerate(nodes):
        item["geometry"] = {"x": 150 + i * 260, "y": 150, "width": 85, "height": 75}
    links = [edge("fiber_a", "core", "server", label="主线", bandwidth="10 Gbps", sourcePort="Gi 0/1", targetPort="eth0"),
             edge("fiber_b", "core", "server", label="备线", bandwidth="1 Gbps", sourcePort="Gi 0/2", targetPort="eth1")]
    yield "parallel", graph("物理直线双链路", nodes, links, algorithm="manual") | {"appearance": {"edgeRouting": "straight"}}


def record_graph(client, path, name, payload, namespace, accept_visual=False):
    started = time.monotonic()
    payload = payload | {"diagramId": namespace + "_" + name.replace("-", "_")}
    response = client.post("/diagrams", json=payload)
    envelope = response.json()
    row = {"name": name, "requestId": response.headers.get("X-Request-Id"), "statusCode": response.status_code}
    if not response.is_success:
        err = envelope["error"]
        details = err.get("details") or {}
        row["error"] = err["code"]
        if accept_visual and err["code"] == "VISUAL_CONFIRMATION_REQUIRED":
            response = client.post("/diagrams/create/confirm", json={key: details[key] for key in ("diagramId", "confirmationToken")})
            response.raise_for_status()
            envelope = response.json()
            row["acceptedVisualWarnings"] = True
            row["confirmationRequestId"] = response.headers.get("X-Request-Id")
        else:
            row["quality"] = details.get("quality")
            row["toolCalls"] = details.get("toolCalls")
            row["details"] = {key: value for key, value in details.items() if key not in {"confirmationToken", "quality", "toolCalls"}}
            return row
    report = envelope["data"]["quality"]
    exported = client.get(f'/diagrams/{payload["diagramId"]}/export/drawio')
    exported.raise_for_status()
    artifact = exported.content
    cells = {cell.get("id"): cell for cell in ET.fromstring(artifact).findall(".//mxCell[@id]")}
    assert all("n_" + obj["id"] in cells for obj in payload["nodes"]), name
    for obj in payload["groups"]:
        assert cells["g_" + obj["id"]].get("parent") == ("g_" + obj["parentId"] if obj.get("parentId") else "1"), name
    for obj in payload["edges"]:
        cell = cells["e_" + obj["id"]]
        assert (cell.get("source"), cell.get("target")) == ("n_" + obj["source"], "n_" + obj["target"]), name
    digest = hashlib.sha256(artifact).hexdigest()
    assert digest == exported.headers["X-Content-SHA256"]
    if report.get("artifactHash"):
        assert report["artifactHash"] == digest and not report["topologyDiff"] and not report["hardConstraintViolations"]
        assert any(call["tool"] == "open_drawio_xml" and call["result"] == "ok" for call in report["toolCalls"])
    (path / (name + ".drawio")).write_bytes(artifact)
    write(path / (name + ".quality.json"), report)
    return row | {"delivered": True, "sha256": digest, "metrics": report.get("visualMetrics"),
                  "toolCalls": report.get("toolCalls"), "durationMs": round((time.monotonic() - started) * 1000)}


def verify_shapes(client, path, namespace):
    cases = read(ROOT / "fixtures/acceptance/v2_shape_truth.json")
    results = []
    for theme, entries in cases.items():
        nodes = []
        for i, (label, kind, expected, *hint) in enumerate(entries):
            item = node(f"shape_{i}", label, kind)
            item["geometry"] = {"x": 50 + 180 * (i % 5), "y": 50 + 138 * (i // 5), "width": 74, "height": 68}
            if hint:
                item["style"] = {"shapeId": expected} if hint[0] == expected else {"iconHint": hint[0]}
            nodes.append(item)
        name = "shapes-" + theme
        drawn = record_graph(client, path, name, graph(name, nodes, [], algorithm="manual", theme=theme), namespace)
        if not drawn.get("delivered"):
            results.extend({"theme": theme, "label": item[0], "expected": item[2], "error": drawn.get("error"),
                            "requestId": drawn["requestId"]} for item in entries)
            continue
        report = read(path / (name + ".quality.json"))
        xml = ET.parse(path / (name + ".drawio"))
        for i, (label, _, expected, *_) in enumerate(entries):
            ident = f"shape_{i}"
            style = xml.find(f'.//mxCell[@id="n_{ident}"]').get("style")
            actual = re.search(r"(?:^|;)aiShapeId=([^;]+)", style or "")
            binding = report["shapeBindings"][ident]
            results.append({"theme": theme, "label": label, "expected": expected, "actual": actual[1] if actual else None,
                            "binding": binding["status"], "correct": bool(actual and actual[1] == expected),
                            "requestId": drawn["requestId"]})
    return {"cases": results, "correct": sum(bool(row.get("correct")) for row in results), "total": len(results)}


def verify(client, output: Path, accept_visual: bool):
    output.mkdir(parents=True, exist_ok=True)
    prefix = "verified_" + uuid4().hex[:8]
    report = {"health": client.get("/health").json()["data"], "confirmedCorpus": [], "representatives": [], "native": []}
    for source in (BASE_CASES, ROOT / "fixtures/acceptance/v1_3_natural_language_complex.json"):
        for case in read(source):
            report["confirmedCorpus"].append(record_graph(client, output, "truth-" + case["id"], confirmed_truth(case), prefix, accept_visual))
    for name, drawing in representatives():
        report["representatives"].append(record_graph(client, output, name, drawing, prefix, accept_visual))
    for case in read(ROOT / "fixtures/acceptance/v1_3_strategy_cases.json"):
        if case["id"] == "er":
            case = case | {"format": "mermaid", "source": (
                "erDiagram\n Author ||--o{ Book : writes\n Author {\n int author_id PK\n string author_name\n }"
                "\n Book {\n int book_id PK\n string title\n }")}
        response = client.post("/drawio/convert", json={"format": case["format"], "source": case["source"], "name": case["id"]})
        response.raise_for_status()
        file = response.content
        xml = ET.fromstring(file)
        assert xml.tag == "mxfile" and xml.findall('.//mxCell[@vertex="1"]')
        assert all(word.encode() in file for word in case["terms"]), case["id"]
        name = "native-" + case["id"]
        (output / (name + ".drawio")).write_bytes(file)
        report["native"].append({"name": name, "requestId": response.headers["X-Request-Id"],
                                 "sha256": hashlib.sha256(file).hexdigest()})
    if report["representatives"][0].get("toolCalls") is not None:
        report["shapes"] = verify_shapes(client, output, prefix)
    write(output / "graphs.json", report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--accept-visual", action="store_true", help="Exercise acceptance of visual warnings for synthetic fixtures.")
    args = parser.parse_args()
    with httpx.Client(base_url=args.base_url.rstrip("/") + "/api/v1", timeout=90, trust_env=False) as api:
        verify(api, args.output, args.accept_visual)
