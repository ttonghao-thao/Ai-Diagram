#!/bin/sh
set -eu

root=${1:?usage: sh deploy/install-drawio-mcp.sh ABSOLUTE_DESTINATION}
revision=b7941af5541ba45edb72d6db164302294bf6cb40
archive_sha256=a5387f817bd320026afdab6d53a9409d3bed875bc6e325163b27b848f62a9305
elk_sha256=95856210cd397f3dc0bdabbf697a86e79ac7e116ee29c0e0a8606f540950e522

case "$root" in /*) ;; *) exit 2 ;; esac

vendor_dir=$(CDPATH= cd "$(dirname "$0")/vendor" && pwd)
archive="$vendor_dir/drawio-mcp.tar.gz"

verify_sha256() {
    digest=$(openssl dgst -sha256 -r "$1")
    if [ "${digest%% *}" != "$2" ]; then
        printf 'SHA-256 mismatch for %s\n' "$3" >&2
        exit 1
    fi
}

# Verify both locked assets before writing to the installation directory.
verify_sha256 "$archive" "$archive_sha256" "drawio-mcp.tar.gz"
elk_file=$(mktemp "${TMPDIR:-/tmp}/studio-drawio-elk.XXXXXX")
trap 'rm -f "$elk_file"' EXIT
gzip -dc "$vendor_dir/drawio-elk.min.js.gz" > "$elk_file"
verify_sha256 "$elk_file" "$elk_sha256" "drawio-elk.min.js"

mkdir -p "$root"
tar -xzf "$archive" -C "$root"
install -m 644 "$elk_file" "$root/drawio-elk.min.js"
install -m 644 "$vendor_dir/drawio-elk.LICENSE" "$root/drawio-elk.LICENSE"
test "$(node -p 'require(process.argv[1]).version' "$root/mcp-tool-server/package.json")" = 1.13.1
test "$(node -p 'require(process.argv[1]).version' "$root/mcp-app-server/package.json")" = 1.11.0

(
  cd "$root/mcp-tool-server"
  npm ci --omit=dev --ignore-scripts --no-audit --no-fund
)
(
  cd "$root/mcp-app-server"
  npm ci --omit=dev --ignore-scripts --no-audit --no-fund
)
printf '%s\n' "$revision" > "$root/AI_DIAGRAM_UPSTREAM_REVISION"
printf 'Installed verified drawio-mcp %s (Tool 1.13.1, App 1.11.0)\n' "$revision"
