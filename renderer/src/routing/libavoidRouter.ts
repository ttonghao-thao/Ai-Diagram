import path from 'node:path';
import { pathToFileURL } from 'node:url';
import type { Geometry, Point } from '../types.js';

export const ROUTING_UPSTREAM = 'b7941af5541ba45edb72d6db164302294bf6cb40';
export type RoutingEngine = 'legacy' | 'libavoid' | 'auto';
export type Pin = [number, number];
export interface RoutingVertex { id: string; box: Geometry }
export interface RoutingRequest {
  id: string;
  source: string;
  target: string;
  exit: Pin;
  entry: Pin;
}
export type RouteSolver = (vertices: RoutingVertex[], edges: RoutingRequest[]) => Record<string, Point[]>;
export interface RoutingOptions {
  engine: RoutingEngine;
  solve?: RouteSolver;
  affectedEdges?: ReadonlySet<string>;
  protectedEdges?: ReadonlySet<string>;
  affectedNodes?: ReadonlySet<string>;
  local?: boolean;
}
export interface RoutingDiagnostics {
  requested: RoutingEngine;
  engine: 'legacy' | 'libavoid' | 'mixed';
  attempted: number;
  accepted: number;
  fallback: number;
  ms: number;
  repairAttempts: number;
  collisionsBefore: number;
  collisionsAfter: number;
  upstreamCommit?: string;
  unavailable?: boolean;
}

interface Constraint { x: number; y: number; dir: number; perimeter?: boolean }
interface RoutingCore {
  constraintForPoint(x: number, y: number, perimeter: boolean): Constraint;
  computeRoutes(
    wasm: unknown,
    vertices: Array<Point & { id: string; w: number; h: number }>,
    edges: Array<{ id: string; source: string; target: string; sourceConstraint: Constraint; targetConstraint: Constraint }>,
    options: { shapeBufferDistance: number; idealNudgingDistance: number },
  ): Record<string, Point[]>;
}

export async function loadRouteSolver(): Promise<RouteSolver> {
  const root = path.resolve(__dirname, '../../../vendor/drawio-mcp/libavoid');
  const bindings = pathToFileURL(path.join(root, 'libavoid-node.mjs')).href;
  const coreFile = pathToFileURL(path.join(root, 'libavoid-routing.mjs')).href;
  const { AvoidLib } = await import(bindings) as {
    AvoidLib: { load(file: string): Promise<void>; getInstance(): unknown };
  };
  await import(coreFile);
  const { AvoidRouting: core } = globalThis as typeof globalThis & { AvoidRouting?: RoutingCore };
  if (!core) throw new Error('libavoid routing core unavailable');
  await AvoidLib.load(path.join(root, 'libavoid.wasm'));
  const wasm = AvoidLib.getInstance();
  return (vertices, edges) => core.computeRoutes(
    wasm,
    vertices.map(({ id, box }) => ({ id, x: box.x, y: box.y, w: box.width, h: box.height })),
    edges.map(({ id, source, target, exit, entry }) => ({
      id, source, target,
      sourceConstraint: core.constraintForPoint(...exit, false),
      targetConstraint: core.constraintForPoint(...entry, false),
    })),
    { shapeBufferDistance: 8, idealNudgingDistance: 8 },
  );
}
