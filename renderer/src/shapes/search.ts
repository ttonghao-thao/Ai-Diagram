import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { shapeCatalog } from './catalog.js';

export async function searchOfficialShapes(query: string, allowed?: string[]): Promise<string[]> {
  const moduleUrl = pathToFileURL(path.resolve(__dirname, '../../../vendor/drawio-mcp/shape-search.mjs'));
  const { buildTagMap, searchShapesWithMeta } = await import(moduleUrl.href) as
    typeof import('../../vendor/drawio-mcp/shape-search.mjs', { with: { 'resolution-mode': 'import' } });
  const ids = allowed ? new Set(allowed) : undefined;
  const index = [...shapeCatalog().values()].filter(asset => !ids || ids.has(asset.id)).map(asset => ({
    // The upstream result retains this field. Carry the local ID instead of any remote image reference.
    style: asset.id,
    w: asset.defaultWidth,
    h: asset.defaultHeight,
    title: asset.name,
    type: asset.library,
    tags: [asset.searchTags, asset.name, asset.nameZh, ...(asset.aliases ?? []), asset.id.replace(/[._-]+/g, ' ')]
      .filter(Boolean).join(' ').normalize('NFKC'),
  }));
  const tags = buildTagMap(index);
  Object.setPrototypeOf(tags, null);
  const normalized = query.normalize('NFKC').trim().toLowerCase();
  if (shapeCatalog().has(normalized) && (!ids || ids.has(normalized))) return [normalized];
  const { results, strong } = searchShapesWithMeta(index, tags, normalized, index.length);
  return (strong ? results : results.slice(0, 40)).map(item => item.style);
}
