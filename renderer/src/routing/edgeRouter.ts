import type { Geometry, GraphDocument, GraphEdge, Point } from '../types.js';
import { edgeCellId, nodeCellId } from '../types.js';
import type { ResolvedDrawing, ResolvedEdge } from '../shapes/resolve.js';
import { ROUTING_UPSTREAM, type Pin, type RoutingOptions, type RoutingRequest } from './libavoidRouter.js';

const EPSILON = 0.001;
const CLEARANCE = 12;

export function center(box: Geometry): Point {
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
}

export function overlaps(a: Geometry, b: Geometry, padding = 0): boolean {
  return a.x < b.x + b.width + padding - EPSILON && b.x < a.x + a.width + padding - EPSILON &&
    a.y < b.y + b.height + padding - EPSILON && b.y < a.y + a.height + padding - EPSILON;
}

/** Open-rectangle intersection, leaving tangent routes on reserved boundaries usable. */
export function crosses(a: Point, b: Point, box: Geometry): boolean {
  let tMin = 0;
  let tMax = 1;
  for (const [axis, size] of [['x', 'width'], ['y', 'height']] as const) {
    const low = box[axis] + EPSILON;
    const high = box[axis] + box[size] - EPSILON;
    const delta = b[axis] - a[axis];
    if (Math.abs(delta) < EPSILON) {
      if (a[axis] <= low || a[axis] >= high) return false;
      continue;
    }
    const t0 = (low - a[axis]) / delta;
    const t1 = (high - a[axis]) / delta;
    tMin = Math.max(tMin, Math.min(t0, t1));
    tMax = Math.min(tMax, Math.max(t0, t1));
    if (tMin >= tMax) return false;
  }
  return true;
}

export function pathCrosses(points: Point[], box: Geometry): boolean {
  return points.some((point, index) => index > 0 && crosses(points[index - 1], point, box));
}

export function orientation(a: Point, b: Point, c: Point): number {
  return (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x);
}

export function segmentsCross(a: Point, b: Point, c: Point, d: Point): boolean {
  return orientation(a, b, c) * orientation(a, b, d) < 0 &&
    orientation(c, d, a) * orientation(c, d, b) < 0;
}

export function labelBox(box: Geometry, size?: { width: number; height: number }): Geometry | undefined {
  if (!size?.height) return undefined;
  return { x: box.x + (box.width - size.width) / 2, y: box.y + box.height, ...size };
}

function clearPath(points: Point[], boxes: Geometry[]): boolean {
  return !boxes.some((box) => pathCrosses(points, box));
}

function compact(points: Point[]): Point[] {
  return points.filter((point, i) => i === 0 || point.x !== points[i - 1].x || point.y !== points[i - 1].y)
    .filter((point, i, all) => i === 0 || i === all.length - 1 ||
      !(['x', 'y'] as const).some((axis) => point[axis] === all[i - 1][axis] && point[axis] === all[i + 1][axis]));
}

function manhattan(a: Point, b: Point): number {
  return Math.abs(a.x - b.x) + Math.abs(a.y - b.y);
}

function orthogonal(a: Point, b: Point, boxes: Geometry[], hints: Point[]): Point[] | undefined {
  const candidates = [[a, { x: b.x, y: a.y }, b], [a, { x: a.x, y: b.y }, b]];
  if (hints.length) {
    candidates.push([a, { x: a.x, y: hints[0].y }, ...hints, { x: b.x, y: hints.at(-1)!.y }, b]);
    candidates.push([a, { x: hints[0].x, y: a.y }, ...hints, { x: hints.at(-1)!.x, y: b.y }, b]);
  }
  // Test nearby corridors and the four outer corridors. Search remains
  // bounded for dense inputs, and the quality report retains any collision.
  const blockers = boxes.filter((box) => candidates.some((points) => pathCrosses(points, box))).slice(0, 16);
  const extents = boxes.length ? {
    minX: Math.min(...boxes.map((g) => g.x)), maxX: Math.max(...boxes.map((g) => g.x + g.width)),
    minY: Math.min(...boxes.map((g) => g.y)), maxY: Math.max(...boxes.map((g) => g.y + g.height)),
  } : undefined;
  const xs = new Set([(a.x + b.x) / 2, ...blockers.flatMap((g) => [g.x - CLEARANCE, g.x + g.width + CLEARANCE])]);
  const ys = new Set([(a.y + b.y) / 2, ...blockers.flatMap((g) => [g.y - CLEARANCE, g.y + g.height + CLEARANCE])]);
  if (extents) {
    xs.add(extents.minX - CLEARANCE); xs.add(extents.maxX + CLEARANCE);
    ys.add(extents.minY - CLEARANCE); ys.add(extents.maxY + CLEARANCE);
  }
  for (const x of xs) candidates.push([a, { x, y: a.y }, { x, y: b.y }, b]);
  for (const y of ys) candidates.push([a, { x: a.x, y }, { x: b.x, y }, b]);
  return candidates.map(compact).filter((path) => path.every((p, i) => !i || p.x === path[i - 1].x || p.y === path[i - 1].y))
    .sort((p, q) => length(p) - length(q) || p.length - q.length).find((path) => clearPath(path, boxes));
}

function length(points: Point[]): number {
  return points.reduce((sum, p, i) => sum + (i ? manhattan(p, points[i - 1]) : 0), 0);
}

function attachment(box: Geometry, next: Point): [number, number] {
  const p = center(box);
  const dx = next.x - p.x;
  const dy = next.y - p.y;
  return Math.abs(dx) > Math.abs(dy) ? [dx < 0 ? 0 : 1, 0.5] : [0.5, dy < 0 ? 0 : 1];
}

function routeStyle(
  edge: ResolvedEdge, source: Geometry, target: Geometry, points: Point[],
  useBends: boolean, legacy: boolean, pins?: [Pin, Pin],
): string {
  const base = edge.style.endsWith(';') ? edge.style : edge.style + ';';
  if (!useBends) return base;
  const a = center(source);
  const b = center(target);
  if (!points.length && a.x === b.x && a.y === b.y) return 'edgeStyle=orthogonalEdgeStyle;' + base;
  const [[exitX, exitY], [entryX, entryY]] = pins ?? [
    attachment(source, points[0] ?? center(target)), attachment(target, points.at(-1) ?? center(source)),
  ];
  const routingStyle = points.length && !legacy ? 'edgeStyle=segmentEdgeStyle' : 'edgeStyle=orthogonalEdgeStyle';
  // Explicit endpoint anchors from the caller stay above automatic anchors.
  return `${routingStyle};exitX=${exitX};exitY=${exitY};entryX=${entryX};entryY=${entryY};${base}`;
}

export function routeDrawing(
  doc: GraphDocument, drawing: ResolvedDrawing, geometries: Map<string, Geometry>,
  hints = new Map<string, Point[]>(), extraObstacles: Geometry[] = [],
  options?: RoutingOptions,
): Map<string, Point[]> {
  const started = performance.now();
  const alternatives = options?.engine && options.engine !== 'legacy' ? options : undefined;
  const candidates: Array<{ request: RoutingRequest; base: ResolvedEdge; source: Geometry; target: Geometry;
    boxes: Geometry[]; path: Point[]; collisions: number }> = [];
  const drawnPaths = new Map<string, Point[]>();
  const affected = new Set(alternatives?.affectedNodes);
  if (alternatives?.local) {
    for (const node of doc.nodes) {
      const before = node.geometry;
      const after = geometries.get(nodeCellId(node.id));
      if (after && (!before || before.x !== after.x || before.y !== after.y ||
          before.width !== after.width || before.height !== after.height)) affected.add(node.id);
    }
  }
  const obstacles = doc.nodes.flatMap((node) => {
    const box = geometries.get(nodeCellId(node.id));
    if (!box) return [];
    const label = labelBox(box, drawing.nodes[node.id].labelSize);
    return [{ id: node.id, box, terminal: true }, ...(label ? [{ id: node.id, box: label, terminal: false }] : [])];
  });
  const paths = new Map<string, Point[]>();
  for (const graphEdge of doc.edges) {
    const edge = drawing.edges[graphEdge.id];
    const source = geometries.get(nodeCellId(graphEdge.source));
    const target = geometries.get(nodeCellId(graphEdge.target));
    if (!source || !target) continue;
    const boxes = obstacles.filter((obstacle) => obstacle.id !== graphEdge.source && obstacle.id !== graphEdge.target)
      .map(({ box }) => box).concat(extraObstacles);
    const a = center(source);
    const b = center(target);
    const manual = graphEdge.waypoints;
    const useBends = !manual && (edge.routing === 'orthogonal' ||
      (edge.routing === 'auto' && (!clearPath([a, b], boxes) || graphEdge.source === graphEdge.target)));
    const waypoints = manual ?? (useBends ? orthogonal(a, b, boxes, hints.get(edgeCellId(graphEdge.id)) ?? [])?.slice(1, -1) : undefined) ?? [];
    const base = alternatives ? { ...edge } : undefined;
    edge.waypoints = waypoints;
    edge.style = routeStyle(edge, source, target, waypoints, useBends, doc.schemaVersion === '1.0');
    if (pathCrosses([a, ...waypoints, b], source) && graphEdge.source === graphEdge.target && !waypoints.length) {
      edge.style = 'orthogonalLoop=1;loopStyle=loopEdgeStyle;' + edge.style;
    }
    if (waypoints.length) paths.set(edgeCellId(graphEdge.id), waypoints);
    if (alternatives) drawnPaths.set(graphEdge.id, pathForEdge(graphEdge, waypoints, geometries, edge.style));
    if (!alternatives || !base || !useBends || graphEdge.source === graphEdge.target || alternatives.protectedEdges?.has(graphEdge.id) ||
        (alternatives.local && !alternatives.affectedEdges?.has(graphEdge.id) &&
          !affected.has(graphEdge.source) && !affected.has(graphEdge.target))) continue;
    if ([graphEdge.source, graphEdge.target].some(id => /(?:^|;)rotation=(?!0(?:;|$))/.test(drawing.nodes[id].style))) continue;
    const exit = connectionPin(edge.style, 'exit');
    const entry = connectionPin(edge.style, 'entry');
    if (!exit || !entry) continue;
    const old = [pinPoint(source, exit), ...waypoints, pinPoint(target, entry)];
    const collisions = boxes.filter(box => pathCrosses(old, box)).length;
    if (alternatives.engine === 'auto' && !collisions) continue;
    candidates.push({ request: { id: graphEdge.id, source: graphEdge.source, target: graphEdge.target, exit, entry },
      base, source, target, boxes, path: old, collisions });
  }
  if (alternatives) {
    let accepted = 0;
    let cleared = 0;
    let unavailable = false;
    // Keep the synchronous WASM solve bounded within the CLI request.
    const batch = obstacles.length + extraObstacles.length <= 500 ? candidates.slice(0, 128) : [];
    let routes: Record<string, Point[]> = Object.create(null);
    if (batch.length) {
      const vertices = obstacles.map(({ id, box, terminal }, index) => ({ id: terminal ? id : `/label/${index}`, box }));
      extraObstacles.forEach((box, index) => vertices.push({ id: `/obstacle/${index}`, box }));
      try {
        if (alternatives.solve) routes = alternatives.solve(vertices, batch.map(({ request }) => request));
        else unavailable = true;
      } catch {
        unavailable = true;
      }
    }
    for (const { request, base, source, target, boxes, path, collisions } of batch) {
      const waypoints = routes[request.id];
      if (!waypoints || waypoints.some(point => !Number.isFinite(point.x) || !Number.isFinite(point.y))) continue;
      const points = [path[0], ...waypoints, path.at(-1)!];
      if (points.some((point, i) => i > 0 && Math.abs(point.x - points[i - 1].x) > EPSILON &&
          Math.abs(point.y - points[i - 1].y) > EPSILON) || !clearPath(points, boxes)) continue;
      if (!collisions) {
        const crossingDelta = pathCrossings(points, drawnPaths, request.id) - pathCrossings(path, drawnPaths, request.id);
        if (crossingDelta > 0 || (crossingDelta === 0 &&
            (waypoints.length > path.length - 2 || length(points) > length(path) + EPSILON))) continue;
      }
      const edge = drawing.edges[request.id];
      edge.waypoints = waypoints;
      edge.style = routeStyle(base, source, target, waypoints, true, false, [request.exit, request.entry]);
      const key = edgeCellId(request.id);
      if (waypoints.length) paths.set(key, waypoints);
      else paths.delete(key);
      drawnPaths.set(request.id, points);
      accepted++;
      cleared += collisions;
    }
    const fallback = candidates.length - accepted;
    const collisionsBefore = candidates.reduce((sum, candidate) => sum + candidate.collisions, 0);
    drawing.routing = { requested: alternatives.engine, engine: accepted ? (fallback ? 'mixed' : 'libavoid') : 'legacy',
      attempted: batch.length, accepted, fallback, ms: performance.now() - started,
      repairAttempts: batch.length && !unavailable ? 1 : 0, collisionsBefore, collisionsAfter: collisionsBefore - cleared,
      ...(batch.length && !unavailable ? { upstreamCommit: ROUTING_UPSTREAM } : {}), ...(unavailable ? { unavailable } : {}) };
    if (unavailable) drawing.warnings.push({ code: 'ROUTING_ENGINE_UNAVAILABLE',
      message: 'libavoid 无法运行，已使用现有路由。', requiresConfirmation: false });
  } else {
    drawing.routing = { requested: 'legacy', engine: 'legacy', attempted: 0, accepted: 0, fallback: 0,
      ms: performance.now() - started, repairAttempts: 0, collisionsBefore: 0, collisionsAfter: 0 };
  }
  return paths;
}

function pathCrossings(points: Point[], drawnPaths: Map<string, Point[]>, edgeId: string): number {
  let crossings = 0;
  for (const [otherId, other] of drawnPaths) {
    if (edgeId === otherId) continue;
    for (let i = 1; i < points.length; i++) {
      for (let j = 1; j < other.length; j++) {
        if (segmentsCross(points[i - 1], points[i], other[j - 1], other[j])) crossings++;
      }
    }
  }
  return crossings;
}

function connectionPin(style: string, side: 'exit' | 'entry'): Pin | undefined {
  const entries = new Map(style.split(';').map(part => {
    const [key, value] = part.split('=', 2);
    return [key, value] as const;
  }));
  const x = Number(entries.get(side + 'X'));
  const y = Number(entries.get(side + 'Y'));
  if (!Number.isFinite(x) || !Number.isFinite(y) || x < 0 || y < 0 || x > 1 || y > 1 ||
      Number(entries.get(side + 'Dx') ?? 0) !== 0 || Number(entries.get(side + 'Dy') ?? 0) !== 0) return undefined;
  return [x, y];
}

function pinPoint(box: Geometry, pin: Pin): Point {
  return { x: box.x + box.width * pin[0], y: box.y + box.height * pin[1] };
}

export function pathForEdge(edge: GraphEdge, points: Point[], geometries: Map<string, Geometry>, style = ''): Point[] {
  const source = geometries.get(nodeCellId(edge.source));
  const target = geometries.get(nodeCellId(edge.target));
  if (!source || !target) return [];
  const exit = connectionPin(style, 'exit');
  const entry = connectionPin(style, 'entry');
  return [exit ? pinPoint(source, exit) : center(source), ...points, entry ? pinPoint(target, entry) : center(target)];
}
