"""Run drawio-mcp's fixed Semantic and Convert engines against the current importer."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.importer.model_map import graph_from_cells
from app.importer.xml_parser import parse_drawio_bytes

UPSTREAM = "b7941af5541ba45edb72d6db164302294bf6cb40"
ENTRYPOINTS = {
    "semantic/index.js": "550e8c10ed515bb118330badb7fa4f69ce13ffe9ecdb1711507a24b8db0549d9",
    "convert/index.js": "f0d83e9cd81fce99abc2bed8391ffa99eb5ce9a3a7150e61c24a9822d504ca6a",
}

NODE_PROGRAM = """
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
const root = process.argv[1];
const readModule = (file) => import(pathToFileURL(path.join(root, 'shared', file)));
const { semanticToXml } = await readModule('semantic/index.js');
const { convertSource } = await readModule('convert/index.js');
const cases = JSON.parse(fs.readFileSync(0, 'utf8'));
for (const item of cases) {
  const result = item.format === 'semantic' ? await semanticToXml(item.source) : await convertSource(item.format, item.source);
  console.log(JSON.stringify({ id: item.id, ...result }));
}
"""


def evaluate(upstream: Path):
    for name, digest in ENTRYPOINTS.items():
        if hashlib.sha256((upstream / "shared" / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"{name} does not match the pinned upstream")
    cases = json.loads((ROOT / "fixtures/acceptance/v1_3_strategy_cases.json").read_text(encoding="utf-8"))
    result = subprocess.run(
        ["node", "--experimental-default-type=module", "--input-type=module", "--eval", NODE_PROGRAM, str(upstream)],
        input=json.dumps(cases), capture_output=True, text=True, check=True, timeout=30,
    )
    rows = []
    for line, case in zip(result.stdout.splitlines(), cases):
        output = json.loads(line)
        if output["id"] != case["id"]:
            raise ValueError("unexpected converter output")
        row = {"id": case["id"], "format": case["format"], "warnings": output.get("warnings", [])}
        if not output.get("xml"):
            row["conversionError"] = output.get("error") or "upstream fallback required"
            rows.append(row)
            continue
        parsed = parse_drawio_bytes(output["xml"].encode("utf-8"))
        mapped = graph_from_cells(parsed, "strategy_trial", "策略试验", "business_architecture")
        row.update({
            "xmlVertices": sum(cell.vertex for cell in parsed.cells),
            "xmlEdges": sum(cell.edge for cell in parsed.cells),
            "retainedXmlTerms": [term for term in case["terms"] if any(term in (cell.value or "") for cell in parsed.cells)],
            "graphNodes": len(mapped.graph.nodes),
            "graphGroups": len(mapped.graph.groups),
            "graphEdges": len(mapped.graph.edges),
            "unknownCells": len(mapped.unknown_cells),
        })
        rows.append(row)
    if len(rows) != len(cases):
        raise ValueError("converter did not return every case")
    graph_schema = json.loads((ROOT / "contracts/graph.schema.json").read_text(encoding="utf-8"))
    return {"upstream": UPSTREAM, "graphDiagramTypes": graph_schema["properties"]["diagramType"]["enum"], "cases": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, required=True, help=f"Local source checkout or archive at {UPSTREAM}.")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(json.dumps(evaluate(args.upstream), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
