"""Validate topology and saved draw.io geometry without changing the drawing."""
from __future__ import annotations

import math
from itertools import combinations, pairwise

from app.importer.model_map import cell_label, parse_style
from app.schemas.api import ApiException, ErrorCode
from app.schemas.graph import Geometry


def geometry(parsed, cell_id: str) -> Geometry | None:
    cell = parsed.cell_by_id.get(cell_id)
    if cell is None or cell.geometry is None or cell.geometry.relative:
        return None
    origin = parsed.absolute_geometry(cell)
    values = [origin["x"], origin["y"], cell.geometry.width, cell.geometry.height]
    if any(value is None or not math.isfinite(value) for value in values) or min(values[2:]) <= 0:
        return None
    return Geometry(x=values[0], y=values[1], width=values[2], height=values[3])


def waypoints(parsed, cell) -> list[tuple[float, float]]:
    parent = parsed.cell_by_id.get(cell.parent)
    origin = parsed.absolute_geometry(parent) if parent else {}
    return [(point["x"] + (origin.get("x") or 0), point["y"] + (origin.get("y") or 0))
            for point in cell.geometry.points] if cell.geometry else []


def check_topology(doc, parsed, mapping: dict, *, strict_groups=True) -> None:
    groups = {mapping[group.id]: group.id for group in doc.groups}
    for obj in [*doc.nodes, *doc.groups]:
        cell = parsed.cell_by_id.get(mapping[obj.id])
        if cell is None or not cell.vertex:
            raise ApiException(ErrorCode.TOPOLOGY_MISMATCH, "图纸缺少业务节点或分组", [obj.id])
        if strict_groups:
            parent = cell.parent
            while parent and parent not in groups:
                ancestor = parsed.cell_by_id.get(parent)
                parent = ancestor.parent if ancestor else None
            expected = getattr(obj, "groupId", getattr(obj, "parentId", None))
            if groups.get(parent) != expected:
                raise ApiException(ErrorCode.TOPOLOGY_MISMATCH, "图纸分组与业务关系不一致", [obj.id])
    for edge in doc.edges:
        cell = parsed.cell_by_id.get(mapping[edge.id])
        if cell is None or not cell.edge or (cell.source, cell.target) != (mapping[edge.source], mapping[edge.target]):
            raise ApiException(ErrorCode.TOPOLOGY_MISMATCH, "图纸连线与业务端点不一致", [edge.id])


def check_official_semantics(authored, returned, mapping: dict) -> None:
    expected_ids, actual_ids = set(authored.cell_by_id), set(returned.cell_by_id)
    if expected_ids != actual_ids:
        raise ApiException(ErrorCode.TOPOLOGY_MISMATCH, "官方输出的对象 ID 与输入不一致",
                           {"missing": sorted(expected_ids - actual_ids)[:20],
                            "unexpected": sorted(actual_ids - expected_ids)[:20]})
    metadata = ("aiKind", "aiDirection", "aiSourcePort", "aiTargetPort", "aiBandwidth", "aiHiddenLabel",
                "aiDeviceType", "aiNetworkRole", "aiShapeId")
    for ident, cell_id in mapping.items():
        old, new = authored.cell_by_id[cell_id], returned.cell_by_id[cell_id]
        before, after = parse_style(old.style), parse_style(new.style)
        if ((old.vertex, old.edge, old.source, old.target) != (new.vertex, new.edge, new.source, new.target)
                or old.vertex and old.parent != new.parent or cell_label(old) != cell_label(new)
                or any(before.get(key) != after.get(key) for key in metadata)):
            raise ApiException(ErrorCode.TOPOLOGY_MISMATCH, "官方输出改变了端点、分组、标签或业务属性", [ident])


def check_style(authored, returned, cell_ids: set[str], routed: set[str]) -> None:
    tool_routing = {"libavoidRouting", "orthogonalLoop", "jettySize", "edgeStyle", "curved", "rounded", "noEdgeStyle"}
    for cell_id in cell_ids:
        before = parse_style(authored.cell_by_id[cell_id].style)
        after = parse_style(returned.cell_by_id[cell_id].style)
        ignored = tool_routing if cell_id in routed else set()
        changed = [key for key, value in before.items() if key not in ignored and after.get(key) != value]
        if changed:
            raise ApiException(ErrorCode.LAYOUT_CONFLICT, "官方输出改变了已绑定的图标或样式",
                               {"relatedIds": [cell_id], "styleKeys": changed})


def check_constraints(doc) -> None:
    positions = {node.id: node.geometry for node in doc.nodes}
    axis = "x" if doc.layout.direction in {"RIGHT", "LEFT"} else "y"
    sign = -1 if doc.layout.direction in {"UP", "LEFT"} else 1

    def coordinate(ident: str, axis: str, mode="center") -> float:
        box = positions[ident]
        size = box.width if axis == "x" else box.height
        return getattr(box, axis) + size * {"start": 0, "center": .5, "end": 1}[mode]

    levels = sorted({round(sign * coordinate(ident, axis)) for ident in positions}) if any(
        rule.type == "rank" for rule in doc.layout.constraints or ()) else []
    for rule in doc.layout.constraints or ():
        if rule.type == "preservePosition":
            continue
        if rule.type == "relativePosition":
            dimension = "y" if rule.position in {"above", "below"} else "x"
            delta = coordinate(rule.target, dimension) - coordinate(rule.source, dimension)
            valid = delta > 0 if rule.position in {"above", "left"} else delta < 0
            ids = [rule.source, rule.target]
        else:
            ids = rule.nodes
            dimension = getattr(rule, "axis", axis)
            values = [coordinate(ident, dimension, getattr(rule, "mode", "center")) for ident in ids]
            if rule.type == "order":
                valid = all(after - before > 1 for before, after in pairwise(values))
            elif rule.type == "rank":
                valid = rule.rank < len(levels) and all(abs(sign * value - levels[rule.rank]) <= 1 for value in values)
            else:
                valid = max(values) - min(values) <= 1
        if not valid:
            raise ApiException(ErrorCode.LAYOUT_CONFLICT, "官方布局结果未满足排列约束",
                               {"constraint": rule.type, "relatedIds": ids})


def overlap(a: Geometry, b: Geometry) -> bool:
    return max(a.x, b.x) < min(a.x + a.width, b.x + b.width) - 0.01 and \
        max(a.y, b.y) < min(a.y + a.height, b.y + b.height) - 0.01


def _intersects(a: tuple[float, float], b: tuple[float, float], box: Geometry) -> bool:
    # Segment/rectangle intersection for inspecting the saved path.
    lo, hi = 0.0, 1.0
    for start, end, lower, upper in zip(a, b, (box.x, box.y), (box.x + box.width, box.y + box.height)):
        if start == end:
            if not lower < start < upper:
                return False
        else:
            t0, t1 = sorted(((lower - start) / (end - start), (upper - start) / (end - start)))
            lo, hi = max(lo, t0), min(hi, t1)
    return hi - lo > 1e-6


def _length(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _path(parsed, edge, cell, boxes, style) -> list[tuple[float, float]]:
    points = waypoints(parsed, cell)
    for end, ident in (("entry", edge.target), ("exit", edge.source)):
        box = boxes.get(ident)
        if box is None:
            continue
        try:
            point = (box.x + box.width * float(style.get(end + "X", .5)) + float(style.get(end + "Dx", 0)),
                     box.y + box.height * float(style.get(end + "Y", .5)) + float(style.get(end + "Dy", 0)))
        except ValueError:
            point = (box.x + box.width / 2, box.y + box.height / 2)
        if end == "exit":
            points.insert(0, point)
        else:
            points.append(point)
    return points


def _segment_relation(a, b, c, d) -> tuple[int, int]:
    def side(p, q, r):
        value = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return 0 if abs(value) <= 1e-5 else (1 if value > 0 else -1)

    ab, ac, cd, ca = side(a, b, c), side(a, b, d), side(c, d, a), side(c, d, b)
    if ab * ac < 0 and cd * ca < 0:
        return 1, 0
    if ab == ac == cd == ca == 0:
        axis = 0 if abs(a[0] - b[0]) >= abs(a[1] - b[1]) else 1
        shared = min(max(a[axis], b[axis]), max(c[axis], d[axis])) - max(min(a[axis], b[axis]), min(c[axis], d[axis]))
        return 0, int(shared >= 2)
    return 0, 0


def _label_box(label, cell_box, style):
    if not label or style.get("verticalLabelPosition") != "bottom":
        return None
    try:
        font = float(style.get("fontSize", 12))
        label_width = float(style.get("labelWidth", 130))
    except ValueError:
        return None
    if not 0 < font <= 200 or not 0 < label_width <= 5000:
        return None
    units = max((sum(1 if ord(ch) > 255 else .56 for ch in line) for line in label.splitlines()), default=1)
    width = max(1, min(label_width, units * font))
    rows = max(len(label.splitlines()), math.ceil(units * font / label_width))
    return Geometry(x=cell_box.x + (cell_box.width - width) / 2, y=cell_box.y + cell_box.height + 2,
                    width=width, height=max(rows, 1) * font * 1.2)


def quality(doc, parsed, mapping: dict, routed: int = 0, warnings=(), *, strict_groups=True,
            bindings: dict | None = None) -> dict:
    check_topology(doc, parsed, mapping, strict_groups=strict_groups)
    boxes = {node.id: geometry(parsed, mapping[node.id]) for node in doc.nodes}
    matched = sum(binding["status"] in {"matched", "selected", "preferred", "standard"} for binding in (bindings or {}).values())
    if bindings is None:
        matched = sum(bool(parse_style(parsed.cell_by_id[mapping[node.id]].style).get("aiShapeId")) for node in doc.nodes)
    issues = [{"severity": "warning", **warning} for warning in warnings]
    labels = {}
    for node in doc.nodes:
        cell = parsed.cell_by_id[mapping[node.id]]
        if boxes[node.id] and (box := _label_box(cell_label(cell), boxes[node.id], parse_style(cell.style))):
            labels[node.id] = box
    node_overlaps, label_overlaps, clipped = 0, 0, 0
    combined = [(ident, "node", box) for ident, box in boxes.items() if box] + [
        (ident, "label", box) for ident, box in labels.items()]
    if len(combined) <= 450:
        for (left, ltype, a), (right, rtype, b) in combinations(combined, 2):
            if left == right or not overlap(a, b):
                continue
            if ltype == rtype == "node":
                node_overlaps += 1
                code, message = "NODE_OVERLAP", "设备图形相互重叠"
            else:
                label_overlaps += 1
                code, message = "NODE_LABEL_OVERLAP", "设备标签可能被其他设备或标签遮挡"
            issues.append({"code": code, "severity": "warning", "relatedIds": [left, right], "message": message})
    else:
        node_overlaps = label_overlaps = None
    groups = {group.id: geometry(parsed, mapping[group.id]) for group in doc.groups}
    for obj in [*doc.groups, *doc.nodes]:
        group_id = getattr(obj, "groupId", getattr(obj, "parentId", None))
        inner = groups.get(obj.id) or boxes.get(obj.id)
        outer = groups.get(group_id)
        if inner and outer and (inner.x < outer.x - .01 or inner.y < outer.y - .01
                                or inner.x + inner.width > outer.x + outer.width + .01
                                or inner.y + inner.height > outer.y + outer.height + .01):
            clipped += 1
            issues.append({"code": "GROUP_OVERFLOW", "severity": "warning", "relatedIds": [obj.id, group_id],
                           "message": "对象图形超出所属分区边框"})
    collisions, line_labels, crossings, shared, bends, unknown_paths = 0, 0, 0, 0, 0, 0
    length = 0.0
    segments = {}
    if len(doc.nodes) * len(doc.edges) <= 100_000:
        for edge in doc.edges:
            cell = parsed.cell_by_id[mapping[edge.id]]
            style = parse_style(cell.style)
            points = _path(parsed, edge, cell, boxes, style)
            if len(points) < 2 or (len(points) == 2 and style.get("edgeStyle") not in {"none", None}
                                   and style.get("libavoidRouting") != "1"):
                unknown_paths += 1
            pair = [(a, b) for a, b in pairwise(points) if _length(a, b) > 1e-6]
            bends += max(0, len(pair) - 1)
            length += sum(_length(a, b) for a, b in pair)
            segments[edge.id] = pair
            hits = [ident for ident, box in boxes.items() if box is not None and ident not in {edge.source, edge.target}
                    and any(_intersects(a, b, box) for a, b in pair)]
            line_labels += sum(ident not in {edge.source, edge.target} and any(_intersects(a, b, box) for a, b in pair)
                               for ident, box in labels.items())
            collisions += len(hits)
            if hits:
                issues.append({"code": "EDGE_DEVICE_COLLISION", "severity": "warning", "relatedIds": [edge.id, *hits[:6]],
                               "message": "保存的线路可能穿过其他设备"})
        if sum(map(len, segments.values())) <= 450:
            for left, right in combinations(segments.values(), 2):
                for a, b in left:
                    for c, d in right:
                        cross, common = _segment_relation(a, b, c, d)
                        crossings += cross
                        shared += common
        else:
            crossings = shared = None
    else:
        collisions = line_labels = crossings = shared = bends = unknown_paths = length = None
    return {"ok": True, "counts": {"nodes": len(doc.nodes), "groups": len(doc.groups), "edges": len(doc.edges),
                                  "matchedShapes": matched, "warnings": len(issues), "errors": 0},
            "issues": issues[:100], "truncated": len(issues) > 100,
            "routing": {"engine": "drawio-mcp/libavoid", "attempted": routed, "accepted": routed, "fallback": 0},
            "routingQuality": {"deviceOrLabelCollisions": collisions, "edgeLabelCollisions": None, "crossings": crossings},
            "visualMetrics": {"nodeOverlaps": node_overlaps, "nodeLabelOverlaps": label_overlaps,
                              "lineLabelOverlaps": line_labels, "deviceCrossings": collisions,
                              "edgeCrossings": crossings, "sharedSegments": shared, "bendCount": bends,
                              "estimatedPathLength": round(length, 1) if length is not None else None,
                              "implicitPaths": unknown_paths, "groupOverflow": clipped, "renderedLabelCollisions": None}}
