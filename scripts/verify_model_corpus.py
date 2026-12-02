"""Verify the existing text and Patch corpus through a running Studio and real MCP."""
from __future__ import annotations

import argparse
import json
import re
import time
import unicodedata
from collections import Counter
from hashlib import sha256
from math import ceil
from pathlib import Path
from uuid import uuid4
from xml.etree import ElementTree as ET

import httpx

ROOT = Path(__file__).resolve().parents[1]
BASE_CASES = ROOT / "fixtures/acceptance/v1_2_natural_language.json"


def label(value: str) -> str:
    return re.sub(r"[\s\-]+", "", unicodedata.normalize("NFKC", value).casefold())


def relation(source: str, target: str, kind: str) -> tuple[str, str, str]:
    a, b = label(source), label(target)
    if kind == "physical":
        a, b = sorted((a, b))
    return a, b, kind


def counts(actual, expected):
    return [(actual & expected).total(), (actual - expected).total(), (expected - actual).total()]


def score(members):
    correct, extra, missing = (sum(values) for values in zip(*members))
    return {"precision": correct / max(1, correct + extra),
            "recall": correct / max(1, correct + missing),
            "f1": 2 * correct / max(1, 2 * correct + extra + missing),
            "correct": correct, "extra": extra, "missing": missing}


def checked(response):
    if not response.is_success:
        raise RuntimeError(response.json().get("error", {}).get("code", f"HTTP_{response.status_code}"))
    return response.json()["data"]


def verify(base_url: str, model: str, output: Path, cases_path: Path, artifacts: Path | None = None) -> None:
    with httpx.Client(base_url=base_url, timeout=240, trust_env=False) as client:
        health = checked(client.get("/api/v1/health"))
        if health["llm"]["provider"] != "openai" or not health["rendererAvailable"]:
            raise SystemExit("验证环境需要真实 OpenAI-compatible 模型和官方 drawio-mcp。")
        run(client, model, output, cases_path, artifacts)


def run(client, model: str, output: Path, cases_path: Path, artifacts: Path | None = None) -> None:
    if artifacts:
        artifacts.mkdir(parents=True, exist_ok=True)
    namespace = "accept_" + uuid4().hex[:10]
    cases = json.loads(cases_path.read_text(encoding="utf-8"))
    rows = []
    for case in cases:
        started = time.perf_counter()
        row = {"id": case["id"], "schemaValid": False, "semanticValid": False, "rendered": False}
        expected_nodes = Counter((label(name), kind) for name, kind in case["nodes"])
        expected_edges = Counter(relation(*edge) for edge in case["edges"])
        nodes, edges = Counter(), Counter()
        phase = "PARSE"
        try:
            parse_response = client.post("/api/v1/diagrams/parse", json={
                "text": case["text"], "diagramType": case["diagramType"],
            })
            row["parseRequestId"] = parse_response.headers.get("X-Request-Id")
            row["parseMs"] = round((time.perf_counter() - started) * 1000)
            if not parse_response.is_success:
                row["parseError"] = parse_response.json()["error"]
            draft = checked(parse_response)
            graph = draft["graph"]
            phase = "SEMANTIC"
            row["schemaValid"] = True
            row["semanticValid"] = draft["schemaValid"]
            row["confirmationQuestions"] = [warning for warning in draft["documentWarnings"] if warning["requiresConfirmation"]]
            row["requiresConfirmation"] = bool(row["confirmationQuestions"])
            row["sourceReview"] = draft.get("sourceReview")
            row["tokenUsage"] = draft.get("tokenUsage")
            if artifacts:
                (artifacts / (case["id"] + ".draft.json")).write_text(
                    json.dumps(draft, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            names = {node["id"]: node["label"] for node in graph["nodes"]}
            nodes = Counter((label(node["label"]), node["kind"]) for node in graph["nodes"])
            edges = Counter(relation(names.get(edge["source"], edge["source"]), names.get(edge["target"], edge["target"]), edge["kind"])
                            for edge in graph["edges"])
            if row["semanticValid"] and not row["requiresConfirmation"]:
                phase = "MCP"
                graph["diagramId"] = namespace + "_" + case["id"]
                drawn = client.post("/api/v1/diagrams", json=graph)
                row["drawRequestId"] = drawn.headers.get("X-Request-Id")
                if not drawn.is_success:
                    error = drawn.json()["error"]
                    if isinstance(error.get("details"), dict):
                        error["details"].pop("confirmationToken", None)
                    row["drawError"] = error
                    phase = {"LAYOUT_CONFLICT": "LAYOUT", "TOPOLOGY_MISMATCH": "OUTPUT",
                             "MATERIAL_NOT_FOUND": "SHAPE", "SHAPE_CONFIRMATION_REQUIRED": "SHAPE",
                             "VISUAL_CONFIRMATION_REQUIRED": "QUALITY", "VERSION_CONFLICT": "SAVE"}.get(error["code"], "MCP")
                report = checked(drawn)["quality"]
                counts_ = report["counts"]
                phase = "OUTPUT"
                artifact = client.get(f'/api/v1/diagrams/{graph["diagramId"]}/export/drawio')
                row["rendered"] = artifact.is_success and ET.fromstring(artifact.content).tag == "mxfile"
                row["toolCalls"] = report.get("toolCalls")
                row["status"] = report.get("status")
                row["artifactHash"] = sha256(artifact.content).hexdigest() if row["rendered"] else None
                if row["rendered"] and artifacts:
                    (artifacts / (case["id"] + ".drawio")).write_bytes(artifact.content)
                    (artifacts / (case["id"] + ".quality.json")).write_text(
                        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                row["matchedShapes"] = counts_["matchedShapes"]
                row["renderedNodes"] = counts_["nodes"]
                row["qualityWarnings"] = counts_["warnings"]
            else:
                row["errors"] = [issue["code"] for issue in draft["semanticErrors"]]
                phase = "CONFIRMATION" if row["requiresConfirmation"] else "SEMANTIC"
        except (RuntimeError, httpx.HTTPError, ET.ParseError) as exc:
            row["error"] = str(exc)
        row["nodes"], row["edges"] = counts(nodes, expected_nodes), counts(edges, expected_edges)
        row["unrequestedPhysicalEdges"] = sum(number for item, number in (edges - expected_edges).items() if item[2] == "physical")
        row["stage"] = "DELIVERED" if row["rendered"] else phase
        row["durationMs"] = round((time.perf_counter() - started) * 1000)
        rows.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)

    reference = json.loads((ROOT / "fixtures/network.graph.json").read_text(encoding="utf-8"))
    patch_cases = (
        ("M01", "只把节点 core_switch 的名称改为主交换机。", "update_node", "core_switch", {"label": "主交换机"}),
        ("M02", "只新增服务器4（id server_04），并用物理线连接核心交换机 core_switch。", "add_node", "server_04", {}),
        ("M03", "只将整图主题切换到 networks 并隐藏连线标签。", "update_theme", "sample_network",
         {"themeId": "networks", "edgeLabelPolicy": "hidden"}),
    )
    patch_results = []
    for id_, instruction, operation, target, changes in patch_cases if cases_path.resolve() == BASE_CASES else ():
        row = {"id": id_, "pass": False}
        started = time.perf_counter()
        try:
            diagram = reference | {"diagramId": namespace + "_" + id_}
            checked(client.post("/api/v1/diagrams", json=diagram))
            path = f'/api/v1/diagrams/{diagram["diagramId"]}'
            response = client.post(path + "/patch/preview", json={"instruction": instruction})
            row["patchRequestId"] = response.headers.get("X-Request-Id")
            prepared = checked(response)
            patch = prepared["patch"]
            ops = patch["operations"]
            matches = [op for op in ops if op["op"] == operation and op["id"] == (diagram["diagramId"] if operation == "update_theme" else target)
                       and all((op.get("changes") or {}).get(k) == v for k, v in changes.items())]
            if id_ == "M02":
                row["pass"] = bool(matches) and len(ops) == 2 and any(
                    op["op"] == "add_edge" and {op["value"]["source"], op["value"]["target"]} == {"server_04", "core_switch"}
                    and op["value"]["kind"] == "physical" for op in ops
                )
            else:
                row["pass"] = bool(matches) and len(ops) == 1
            if row["pass"]:
                row["saved"] = checked(client.post(path + "/patch/apply", json={
                    "baseVersion": 1, "confirmationToken": prepared["confirmationToken"],
                }))["version"]["version"] == 2
        except RuntimeError as exc:
            row["error"] = str(exc)
        row["durationMs"] = round((time.perf_counter() - started) * 1000)
        patch_results.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)

    durations = sorted(row["durationMs"] for row in rows)
    report = {"model": model, "inputSha256": sha256(cases_path.read_bytes()).hexdigest(), "repetitions": 1,
              "durationMs": {"p50": durations[ceil(len(rows) * .5) - 1], "p95": durations[ceil(len(rows) * .95) - 1]},
              "caseFile": cases_path.name,
              "cases": rows, "total": len(rows), "schemaValid": sum(row["schemaValid"] for row in rows),
              "semanticValid": sum(row["semanticValid"] for row in rows),
              "rendered": sum(row["rendered"] for row in rows),
              "nodes": score([row["nodes"] for row in rows]),
              "edges": score([row["edges"] for row in rows]),
              "unrequestedPhysicalEdges": sum(row["unrequestedPhysicalEdges"] for row in rows),
              "matchedShapes": sum(row.get("matchedShapes", 0) for row in rows),
              "renderedNodes": sum(row.get("renderedNodes", 0) for row in rows),
              "patches": patch_results}
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "cases"}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--model", required=True, help="Configured model used for this verification")
    parser.add_argument("--cases", type=Path, default=BASE_CASES, help="Score a separate generation corpus.")
    parser.add_argument("--artifacts", type=Path, help="Write synthetic drafts, native files and version quality reports.")
    args = parser.parse_args()
    verify(args.base_url, args.model, args.output, args.cases, args.artifacts)
