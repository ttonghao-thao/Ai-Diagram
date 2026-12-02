#!/bin/sh
set -eu

root=${1:?usage: sh deploy/install-drawio-mcp.sh ABSOLUTE_DESTINATION}
revision=b7941af5541ba45edb72d6db164302294bf6cb40
elk_sha256=95856210cd397f3dc0bdabbf697a86e79ac7e116ee29c0e0a8606f540950e522

case "$root" in /*) ;; *) exit 2 ;; esac
mkdir -p "$root"
git -C "$root" init -q
git -C "$root" fetch -q --depth=1 https://github.com/jgraph/drawio-mcp.git "$revision"
git -C "$root" checkout -q --detach FETCH_HEAD
test "$(git -C "$root" rev-parse HEAD)" = "$revision"
test "$(node -p 'require(process.argv[1]).version' "$root/mcp-tool-server/package.json")" = 1.13.1
test "$(node -p 'require(process.argv[1]).version' "$root/mcp-app-server/package.json")" = 1.11.0

# The official Tool Server evaluates this draw.io browser bundle for its headless ELK pass.
# Acquire it only during installation and verify the bytes before use.
curl --proto '=https' --retry 2 --fail --silent --show-error --location \
  https://viewer.diagrams.net/js/elk/drawio-elk.min.js -o "$root/drawio-elk.min.js"
actual=$(openssl dgst -sha256 -r "$root/drawio-elk.min.js")
test "${actual%% *}" = "$elk_sha256"
(
  cd "$root/mcp-tool-server"
  npm ci --omit=dev --ignore-scripts --no-audit --no-fund
)
(
  cd "$root/mcp-app-server"
  npm ci --omit=dev --ignore-scripts --no-audit --no-fund
)
printf '%s\n' "$revision" > "$root/AI_DIAGRAM_UPSTREAM_REVISION"
