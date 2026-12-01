import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { guardDrawioXml, parseDrawioXml, validateStructure } from './xmlReader.js';
import { RenderError } from '../errors.js';

export async function repairDrawioXml(source: string, normalize: boolean) {
  guardDrawioXml(source);
  const vendor = path.resolve(__dirname, '../../../vendor/drawio-mcp/xml');
  const localModule = (file: string) => pathToFileURL(path.join(vendor, file)).href;
  const { repairDiagramXml } = await import(localModule('repair-xml.js')) as {
    repairDiagramXml(xml: string): { xml: string; repairs: string[] };
  };
  const repaired = repairDiagramXml(source);
  const before = parseDrawioXml(repaired.xml);
  let result = { xml: repaired.xml, changed: 0 };
  if (normalize) {
    const { normalizeDiagram } = await import(localModule('normalize-model.js')) as {
      normalizeDiagram(xml: string): { xml: string; changed: number };
    };
    result = normalizeDiagram(repaired.xml);
  }
  const after = parseDrawioXml(result.xml);
  const issues = validateStructure(after);
  if (issues.length) throw new RenderError('DRAWIO_PARSE_FAILED', issues[0].message);
  if (before.cells.length !== after.cells.length || before.cells.some(cell => {
    const current = after.cellById.get(cell.id);
    return !current || current.source !== cell.source || current.target !== cell.target || current.vertex !== cell.vertex ||
      current.edge !== cell.edge || (cell.vertex && cell.parent !== current.parent);
  })) throw new RenderError('TOPOLOGY_MISMATCH', 'XML normalization changed cell IDs or topology');
  return { xml: result.xml, report: { repairs: repaired.repairs, normalizedCells: result.changed } };
}
