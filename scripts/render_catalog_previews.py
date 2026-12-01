"""Build the bundled PNG previews with the pinned draw.io Viewer offline."""
from __future__ import annotations

import argparse
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

from render_classic_previews import ASSETS, drawing, sha256

ORIGIN = "http://127.0.0.1:21827"
WIDTH, HEIGHT = 144, 108
COLUMNS, ROWS = 8, 8
BACKGROUND = "#f2f5f8"
HTML = f"""<!doctype html><meta charset="utf-8"><style>
body{{margin:0;background:{BACKGROUND}}}
main{{display:grid;grid-template-columns:repeat({COLUMNS},{WIDTH}px)}}
.tile{{width:{WIDTH}px;height:{HEIGHT}px;display:flex;align-items:center;justify-content:center;overflow:hidden}}
.mxgraph{{min-width:1px;display:block}}
</style><main></main><script>
window.STENCIL_PATH="/stencils";window.SHAPES_PATH="/shapes";window.STYLE_PATH="/styles";
</script><script src="/js/viewer-static.min.js"></script><script src="/js/stencils.min.js"></script>"""
SHOW_TILES = """entries => entries.map(({id, xml}) => {
  const tile = document.createElement('div');
  tile.className = 'tile';
  const mount = document.createElement('div');
  mount.className = 'mxgraph';
  tile.append(mount);
  document.querySelector('main').append(tile);
  mount.dataset.mxgraph = JSON.stringify({xml, nav: false, zoom: 1, resize: true, toolbar: ''});
  let registered = false;
  GraphViewer.createViewerForElement(mount, viewer => {
    const cell = viewer.graph.model.getCell('2');
    const state = viewer.graph.view.getState(cell);
    registered = !!(state.shape?.stencil || mxCellRenderer.defaultShapes[state.style.shape]);
  });
  return registered ? null : id;
}).filter(Boolean)"""


def render(webapp: Path, chrome: str) -> None:
    catalog = ASSETS / "catalogs"
    previews = ASSETS / "previews"
    manifest = json.loads((catalog / "manifest.json").read_text())
    files = {}
    for name, digest in manifest["catalogPreview"]["webappSha256"].items():
        file = webapp / name
        if sha256(file) != digest:
            raise SystemExit(f"draw.io resource digest differs: {name}")
        files[f"{ORIGIN}/{name}"] = file

    entries = json.loads((catalog / "drawio-search-index.json").read_text())
    entries = [entry for entry in entries if not (previews / f"{entry['id']}.png").is_file()]
    blank = Image.new("RGB", (WIDTH, HEIGHT), BACKGROUND)
    blocked = set()

    def respond(route):
        url = route.request.url
        if url == ORIGIN + "/":
            route.fulfill(body=HTML, content_type="text/html")
        elif url in files:
            file = files[url]
            route.fulfill(path=file, content_type="text/javascript" if file.suffix == ".js" else "application/xml")
        else:
            blocked.add(url)
            route.abort()

    with TemporaryDirectory(dir=previews) as temporary, sync_playwright() as playwright:
        result = Path(temporary) / "catalog.zip"
        browser = playwright.chromium.launch(executable_path=chrome)
        page = browser.new_page(viewport={"width": WIDTH * COLUMNS, "height": HEIGHT * ROWS})
        page.route("**/*", respond)
        batch_size = COLUMNS * ROWS
        with ZipFile(result, "w") as archive:
            for first in range(0, len(entries), batch_size):
                batch = entries[first:first + batch_size]
                page.goto(ORIGIN + "/", wait_until="load")
                missing = page.evaluate(SHOW_TILES, [{"id": item["id"], "xml": drawing(item)} for item in batch])
                if missing:
                    raise RuntimeError(f"unregistered native stencils: {missing}")
                sheet = Image.open(io.BytesIO(page.screenshot())).convert("RGB")
                for index, entry in enumerate(batch):
                    row, column = divmod(index, COLUMNS)
                    x, y = column * WIDTH, row * HEIGHT
                    icon = sheet.crop((x, y, x + WIDTH, y + HEIGHT))
                    if ImageChops.difference(icon, blank).getbbox() is None:
                        raise RuntimeError(f"blank native preview: {entry['id']}")
                    encoded = io.BytesIO()
                    icon.save(encoded, format="PNG", optimize=True)
                    archive.writestr(entry["id"] + ".png", encoded.getvalue())
        browser.close()
        if blocked:
            raise RuntimeError(f"preview required extra resources: {sorted(blocked)}")
        result.replace(previews / "catalog.zip")
    print(f"Bundled {len(entries)} native PNG previews")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--drawio-webapp", type=Path, required=True)
    parser.add_argument("--chrome", required=True)
    args = parser.parse_args()
    render(args.drawio_webapp, args.chrome)
