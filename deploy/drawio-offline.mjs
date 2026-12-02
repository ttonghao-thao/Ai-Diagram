// The pinned servers use fetch for CDN code, search supplementation and viewer version checks.
// Tool Server uses the verified local ELK file and its own bundled libavoid WASM/core.
Object.defineProperty(globalThis, 'fetch', {
  value: async () => { throw new Error('Outbound fetch is disabled for drawio-mcp'); },
  writable: false,
  configurable: false,
});
