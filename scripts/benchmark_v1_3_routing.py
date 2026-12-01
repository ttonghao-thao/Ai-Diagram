"""Compare the shipped routing engines on identical GraphDocument inputs."""
from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "renderer/dist/src/cli.js"
XSD = ROOT / "renderer/vendor/drawio-mcp/xml/mxfile.xsd"
FIXTURES = (
    "network.graph.json", "templates/enterprise_network.graph.json", "v1_2_network.graph.json",
    "templates/multi_site_network.graph.json", "business.graph.json", "acceptance/v1_3_routing_obstacles.graph.json",
)


def structure(drawio: Path):
    cells = ET.parse(drawio).findall("diagram/mxGraphModel/root/mxCell")
    return [
        (cell.get("id"), cell.get("parent"), cell.get("source"), cell.get("target"),
         tuple(sorted(cell.find("mxGeometry").attrib.items())) if cell.get("vertex") == "1" else ())
        for cell in cells
    ]


def invoke(command, *args):
    return subprocess.run([command, *args], check=True, capture_output=True, timeout=60)


def run(xsd: bool):
    rows = []
    with tempfile.TemporaryDirectory(prefix="ai-diagram-routing-") as folder:
        drawio, report, context = [Path(folder) / name for name in ("diagram.drawio", "report.json", "context.json")]
        for fixture in FIXTURES:
            expected = None
            for engine in ("legacy", "libavoid", "auto"):
                context.write_text(json.dumps({"routingEngine": engine}), encoding="utf-8")
                invoke("node", CLI, "generate", "--input", ROOT / "fixtures" / fixture,
                       "--output", drawio, "--report", report, "--context", context)
                invoke("node", CLI, "validate", "--input", drawio)
                if xsd:
                    invoke("xmllint", "--nonet", "--noout", "--schema", XSD, drawio)
                actual = structure(drawio)
                if expected is None:
                    expected = actual
                if expected != actual:
                    raise ValueError(f"{fixture}: {engine} changed IDs, containment, endpoints or vertex geometry")
                quality = json.loads(report.read_text(encoding="utf-8"))
                rows.append({"fixture": fixture, "engine": engine, "routing": quality["routing"],
                             "quality": quality["routingQuality"], "counts": quality["counts"]})
    return {"schemaValidation": xsd, "cases": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xsd", action="store_true", help="Run the shipped mxfile XSD using local xmllint.")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(json.dumps(run(args.xsd), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
