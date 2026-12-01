#!/usr/bin/env node
/**
 * Phase 0 renderer CLI (docs/03 section 8):
 *   ai-diagram-renderer generate --input <graph.json> --output <file.drawio>
 *   ai-diagram-renderer validate  --input <file.drawio>
 *
 * Exit codes: 0 = success, 1 = validation/content errors, 2 = usage/IO/internal errors.
 */
import { readFileSync, writeFileSync, mkdirSync, existsSync } from 'node:fs';
import path from 'node:path';
import { GraphValidationError, RenderError, type ValidationIssue } from './errors.js';
import { layoutGraph } from './layout/elkLayout.js';
import { layoutLocal, type LocalLayoutOptions } from './layout/localLayout.js';
import { checkQuality, type QualityContext } from './quality/check.js';
import { resolveDrawing, type ResolveOptions } from './shapes/resolve.js';
import { serializeDrawio } from './drawio/xmlWriter.js';
import { parseDrawioXml, validateStructure } from './drawio/xmlReader.js';
import { repairDrawioXml } from './drawio/xmlRepair.js';
import { loadCustomIcons } from './shapes/iconRegistry.js';
import { searchOfficialShapes } from './shapes/search.js';
import { loadRouteSolver, type RoutingEngine, type RoutingOptions } from './routing/libavoidRouter.js';
import { validateGraph } from './validate.js';

function printIssues(issues: ValidationIssue[]): void {
  for (const i of issues) {
    const ids = i.relatedIds.length ? ` [ids: ${i.relatedIds.join(', ')}]` : '';
    console.error(`ERROR ${i.code}: ${i.message}${ids}`);
  }
}

function readJsonFile(file: string): unknown {
  const text = readFileSync(file, 'utf8');
  try {
    return JSON.parse(text);
  } catch (err) {
    throw new RenderError('SCHEMA_INVALID', `${file} is not valid JSON: ${err instanceof Error ? err.message : String(err)}`);
  }
}

function argValue(args: string[], flag: string, command: string): string {
  const idx = args.indexOf(flag);
  if (idx < 0 || idx + 1 >= args.length) {
    throw new RenderError('USAGE', `${command} requires ${flag} <path>`);
  }
  return args[idx + 1];
}

function optionalArgValue(args: string[], flag: string): string | undefined {
  const idx = args.indexOf(flag);
  if (idx < 0) return undefined;
  if (idx + 1 >= args.length) {
    throw new RenderError('USAGE', `${flag} requires a directory path`);
  }
  return args[idx + 1];
}

interface RendererContext extends ResolveOptions, LocalLayoutOptions, QualityContext {
  scope?: 'local' | 'global';
  routingEngine?: RoutingEngine;
  routableEdges?: string[];
  protectedRoutingEdges?: string[];
  routingChangedNodes?: string[];
}

async function routingOptions(context: RendererContext): Promise<RoutingOptions | undefined> {
  const engine = context.routingEngine ?? 'legacy';
  if (engine === 'legacy') return undefined;
  if (engine !== 'libavoid' && engine !== 'auto') throw new RenderError('SCHEMA_INVALID', 'invalid routing engine');
  const solve = await loadRouteSolver().catch(() => undefined);
  return { engine, solve, affectedEdges: new Set(context.routableEdges),
    protectedEdges: new Set(context.protectedRoutingEdges), affectedNodes: new Set(context.routingChangedNodes),
    local: context.scope === 'local' };
}

function writeOutput(file: string, body: string, exclusive = false): void {
  mkdirSync(path.dirname(path.resolve(file)), { recursive: true });
  writeFileSync(file, body, { encoding: 'utf8', flag: exclusive ? 'wx' : 'w' });
}

function drawingInput(args: string[], command: string) {
  const input = argValue(args, '--input', command);
  const output = argValue(args, '--output', command);
  const contextPath = optionalArgValue(args, '--context');
  const context = contextPath ? readJsonFile(contextPath) as RendererContext : {};
  const iconsDir = optionalArgValue(args, '--icons-dir') ?? path.resolve(__dirname, '..', '..', 'assets', 'icons');
  const customIcons = existsSync(iconsDir) ? loadCustomIcons(iconsDir) : new Map();
  const { doc, warnings } = validateGraph(readJsonFile(input));
  return { doc, warnings, output, context, drawing: resolveDrawing(doc, { ...context, customIcons }) };
}

async function cmdGenerate(args: string[]): Promise<number> {
  const started = performance.now();
  const { doc, warnings, drawing, output, context } = drawingInput(args, 'generate');
  const resolvedAt = performance.now();
  const layout = await layoutGraph(doc, drawing, context.unknownBoxes, await routingOptions(context));
  const laidOutAt = performance.now();
  const xml = serializeDrawio(doc, layout);
  const serializedAt = performance.now();
  const reportPath = optionalArgValue(args, '--report');
  if (reportPath) {
    const report = checkQuality(doc, drawing, parseDrawioXml(xml), context);
    const metrics = { resolveMs: resolvedAt - started, layoutMs: laidOutAt - resolvedAt, xmlMs: serializedAt - laidOutAt };
    writeOutput(reportPath, JSON.stringify({ ...report, metrics }));
    if (!report.ok) throw new RenderError('TOPOLOGY_MISMATCH', 'generated drawing failed quality checks');
  }
  writeOutput(output, xml);
  for (const w of [...warnings, ...drawing.warnings]) console.error(`WARNING ${w.code}: ${w.message}`);
  console.log(`OK generated ${output}: ${layout.geometries.size} vertices, ${doc.edges.length} edges, page ${layout.pageWidth}x${layout.pageHeight}`);
  return 0;
}

async function cmdResolve(args: string[]): Promise<number> {
  const { doc, drawing, output, context } = drawingInput(args, 'resolve');
  const routing = await routingOptions(context);
  const layout = context.scope === 'local' ? layoutLocal(doc, drawing, context, routing) :
    await layoutGraph(doc, drawing, context.unknownBoxes, routing);
  writeOutput(output, JSON.stringify({ ...drawing, pageWidth: layout.pageWidth, pageHeight: layout.pageHeight }));
  return 0;
}

function cmdQuality(args: string[]): number {
  const { doc, drawing, output, context } = drawingInput(args, 'quality');
  const xml = readFileSync(argValue(args, '--drawio', 'quality'), 'utf8');
  writeOutput(output, JSON.stringify(checkQuality(doc, drawing, parseDrawioXml(xml), context)));
  return 0;
}

function cmdValidate(args: string[]): number {
  const input = argValue(args, '--input', 'validate');
  const xml = readFileSync(input, 'utf8');
  const parsed = parseDrawioXml(xml);
  const issues = validateStructure(parsed);
  if (issues.length) {
    printIssues(issues);
    return 1;
  }
  const vertices = parsed.cells.filter((c) => c.vertex).length;
  const edges = parsed.cells.filter((c) => c.edge).length;
  const groups = parsed.cells.filter((c) => c.vertex && c.id.startsWith('g_')).length;
  console.log(
    `OK ${input}: ${parsed.cells.length} cells (${vertices} vertices incl. ${groups} groups, ${edges} edges), page ${parsed.pageWidth}x${parsed.pageHeight}, name "${parsed.pageName ?? ''}"`,
  );
  return 0;
}

function printUsage(): void {
  console.log(`Usage: node dist/src/cli.js <command> [options]

Commands:
  generate --input <graph.json> --output <file.drawio> [--context <context.json>]   Run ELK layout and write draw.io XML
  resolve   --input <graph.json> --output <resolved.json> [--context <context.json>]
  quality   --input <graph.json> --drawio <file.drawio> --output <quality.json>
  shape-search --input <query.json> --output <ids.json>  Rank local catalog IDs
  repair --input <file.drawio> --output <candidate.drawio> [--normalize] [--report <diff.json>]
  validate  --input <file.drawio>                                            Structural validation of an uncompressed draw.io file

Options:
  --icons-dir <dir>   Local directory of custom SVG icons (<kind>.svg / <deviceType>.svg),
                      embedded as base64 data URIs (no online loading). Default: assets/icons.

Exit codes: 0 success, 1 validation/content errors, 2 usage/IO errors.`);
}

async function main(argv: string[]): Promise<number> {
  const [command, ...rest] = argv;
  if (command === 'generate') {
    return await cmdGenerate(rest);
  }
  if (command === 'resolve') return await cmdResolve(rest);
  if (command === 'quality') return cmdQuality(rest);
  if (command === 'repair') {
    const input = argValue(rest, '--input', command);
    const output = argValue(rest, '--output', command);
    if (path.resolve(input) === path.resolve(output) || existsSync(output)) {
      throw new RenderError('USAGE', 'repair requires a new output file');
    }
    const report = optionalArgValue(rest, '--report');
    if (report && (existsSync(report) || path.resolve(report) === path.resolve(output))) {
      throw new RenderError('USAGE', 'repair requires a new and separate report file');
    }
    const result = await repairDrawioXml(readFileSync(input, 'utf8'), rest.includes('--normalize'));
    writeOutput(output, result.xml, true);
    if (report) writeOutput(report, JSON.stringify(result.report), true);
    return 0;
  }
  if (command === 'shape-search') {
    const raw = readJsonFile(argValue(rest, '--input', command)) as { query?: unknown; ids?: unknown } | null;
    if (typeof raw?.query !== 'string' || raw.query.length > 320 ||
        (raw.ids !== undefined && (!Array.isArray(raw.ids) || raw.ids.length > 5000 ||
          raw.ids.some(id => typeof id !== 'string')))) {
      throw new RenderError('SCHEMA_INVALID', 'shape-search expects a query and optional catalog IDs');
    }
    const ids = await searchOfficialShapes(raw.query, raw.ids);
    writeOutput(argValue(rest, '--output', command), JSON.stringify(ids));
    return 0;
  }
  if (command === 'validate') {
    return cmdValidate(rest);
  }
  printUsage();
  return command === undefined ? 0 : 2;
}

main(process.argv.slice(2)).then(
  (code) => process.exit(code),
  (err: unknown) => {
    if (err instanceof GraphValidationError) {
      printIssues(err.issues);
      process.exit(1);
      return;
    }
    if (err instanceof RenderError) {
      console.error(`ERROR ${err.code}: ${err.message}`);
      process.exit(err.code === 'USAGE' ? 2 : 1);
      return;
    }
    console.error('ERROR INTERNAL:', err instanceof Error ? err.stack : String(err));
    process.exit(2);
  },
);
