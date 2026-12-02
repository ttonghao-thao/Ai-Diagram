"""Capture native diagrams and rendered positions using the official draw.io Viewer."""
from __future__ import annotations

import argparse
import hashlib
import json
from itertools import combinations, pairwise
from pathlib import Path
from xml.etree import ElementTree as ET

from playwright.sync_api import TimeoutError as PlaywrightTimeout, sync_playwright

from app.schemas.graph import Geometry
from app.services.drawing_checks import _intersects, _segment_relation, overlap


_LOAD = """xml => {
    const frame = document.querySelector('#drawing');
    frame.setAttribute('data-mxgraph', JSON.stringify({xml, toolbar: '', nav: false, border: 20, resize: true}));
    GraphViewer.createViewerForElement(frame, viewer => window.caseViewer = viewer);
}"""
_READ = """() => {
    const graph = window.caseViewer.graph;
    const bounds = box => box ? {x: box.x, y: box.y, width: box.width, height: box.height} : null;
    return Object.values(graph.getModel().cells).filter(cell => cell.vertex || cell.edge).map(cell => {
        const state = graph.view.getState(cell);
        return {id: cell.id, vertex: !!cell.vertex, edge: !!cell.edge, source: cell.source?.id ?? null,
                target: cell.target?.id ?? null, bounds: bounds(state), label: bounds(state?.text?.boundingBox),
                points: state?.absolutePoints?.filter(Boolean).map(({x,y}) => [x,y]) ?? [],
                nativeStencil: typeof state?.style?.shape === 'string' && state.style.shape.startsWith('mxgraph.')
                               ? !!state.shape?.stencil || !!mxCellRenderer.defaultShapes?.[state.style.shape] : null};
    });
}"""


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def measure(states, filename):
    # Studio-managed node IDs exclude swimlanes and any decoration. Other
    # native formats are verified against editable cells and visual evidence.
    is_studio = any(cell["id"].startswith("n_") for cell in states)
    nodes = {cell["id"]: Geometry(**cell["bounds"]) for cell in states
             if cell["vertex"] and cell["bounds"] and cell["id"].startswith("n_")}
    labels = {cell["id"]: Geometry(**cell["label"]) for cell in states
              if cell["label"] and cell["label"]["width"] > 0 and cell["label"]["height"] > 0}
    lines = [cell for cell in states if cell["edge"] and cell["id"].startswith("e_")]
    crossings = [[line["id"], ident] for line in lines for ident, box in nodes.items()
                 if ident not in {line["source"], line["target"]}
                 and any(_intersects(a, b, box) for a, b in pairwise(line["points"]))]
    node_overlap = [[a, b] for (a, box), (b, other) in combinations(nodes.items(), 2) if overlap(box, other)]
    label_overlap = [[a, b] for (a, box), (b, other) in combinations(labels.items(), 2) if overlap(box, other)]
    edge_crossings = shared_segments = 0
    for left, right in combinations(lines, 2):
        for a, b in pairwise(left["points"]):
            for c, d in pairwise(right["points"]):
                if a != b and c != d:
                    cross, shared = _segment_relation(a, b, c, d)
                    edge_crossings += cross
                    shared_segments += shared
    unresolved = [cell["id"] for cell in states if cell["nativeStencil"] is False]
    return {"name": filename, "renderedVertices": sum(cell["vertex"] for cell in states),
            "renderedEdges": sum(cell["edge"] for cell in states),
            "missingRenderedCells": [cell["id"] for cell in states if cell["bounds"] is None],
            "deviceCrossings": crossings if is_studio else None, "nodeOverlaps": node_overlap if is_studio else None,
            "edgeCrossings": edge_crossings if is_studio else None, "sharedSegments": shared_segments if is_studio else None,
            "labelOverlaps": label_overlap, "unresolvedStencils": unresolved}


def render(viewer: Path, output: Path, browser: str | None, drawings: list[Path]):
    output.mkdir(parents=True, exist_ok=True)
    result = {"viewerSha256": digest(viewer), "drawings": []}
    with sync_playwright() as playwright:
        chromium = playwright.chromium.launch(executable_path=browser, headless=True)
        result["browserVersion"] = chromium.version
        page = chromium.new_page(viewport={"width": 2500, "height": 2300}, device_scale_factor=1, color_scheme="light")
        for diagram in drawings:
            xml = diagram.read_text(encoding="utf-8")
            assert ET.fromstring(xml).tag == "mxfile"
            page.set_content('<!doctype html><meta charset="UTF-8"><body style="margin:20px;background:white">'
                             '<div id="drawing" style="display:inline-block;min-width:40px;min-height:40px"></div></body>')
            page.add_script_tag(path=viewer)
            page.evaluate(_LOAD, xml)
            page.wait_for_function('window.caseViewer?.graph?.view?.states && document.querySelector("#drawing svg")')
            page.evaluate("document.fonts.ready")
            states = page.evaluate(_READ)
            result_ = measure(states, diagram.name)
            if result_["unresolvedStencils"]:
                try:
                    page.wait_for_function("""() => {
                    const graph = window.caseViewer.graph;
                    return Object.values(graph.getModel().cells).filter(cell => cell.vertex).every(cell => {
                        const state = graph.view.getState(cell);
                        return !state?.style?.shape?.startsWith('mxgraph.') || state.shape?.stencil ||
                               mxCellRenderer.defaultShapes?.[state.style.shape];
                    });
                    }""", timeout=5000)
                except PlaywrightTimeout:
                    pass
                result_ = measure(page.evaluate(_READ), diagram.name)
            screenshot = output / (diagram.stem + ".png")
            page.locator("#drawing").screenshot(path=screenshot)
            result["drawings"].append(result_ | {"artifactSha256": digest(diagram), "screenshotSha256": digest(screenshot)})
            print(diagram.name, len(result_["deviceCrossings"] or []), len(result_["labelOverlaps"]), flush=True)
        chromium.close()
    (output / "browser-rendering.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--viewer", type=Path, required=True, help="Official viewer-static.min.js download.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--browser", help="Chromium executable path.")
    parser.add_argument("drawing", type=Path, nargs="+")
    args = parser.parse_args()
    render(args.viewer, args.output, args.browser, args.drawing)
