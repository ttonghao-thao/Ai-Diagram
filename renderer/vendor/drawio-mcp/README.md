# Pinned drawio-mcp components

Upstream commit `b7941af5541ba45edb72d6db164302294bf6cb40`. [Source tree](https://github.com/jgraph/drawio-mcp/tree/b7941af5541ba45edb72d6db164302294bf6cb40)

| Local component | Upstream location | License |
|---|---|---|
| `shape-search.mjs` | `shared/shape-search.js` | Apache-2.0 |
| `xml/{mx-model,mx-xml,normalize-model,repair-xml}.js` and `xml/mxfile.xsd` | `shared/` | Apache-2.0 |
| `libavoid/libavoid-routing.mjs` | `mcp-tool-server/vendor/libavoid/libavoid-routing.js` | Apache-2.0 drawio-mcp source snapshot |
| `libavoid/libavoid-node.mjs` and `libavoid/libavoid.wasm` | `mcp-tool-server/vendor/libavoid/` | LGPL-2.1-or-later, libavoid-js 0.5.0-beta.5 |

The upstream files are unmodified. Node loads the pinned WASM by local path. Corresponding bindings source and build instructions are available in the libavoid-js project. [Bindings source](https://github.com/Aksem/libavoid-js) · [Upstream vendoring details](https://github.com/jgraph/drawio-mcp/blob/b7941af5541ba45edb72d6db164302294bf6cb40/mcp-tool-server/vendor/libavoid/README.md)

Verify the snapshot from this directory with `shasum -a 256 -c SHA256SUMS`.
