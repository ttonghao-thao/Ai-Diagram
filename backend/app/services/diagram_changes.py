"""Run official drawing passes and commit only the authorized cell changes."""
from __future__ import annotations

import asyncio
import hashlib
import time
from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass
import xml.etree.ElementTree as ET

from app.importer.model_map import diff_graphs, parse_style
from app.importer.visual import cell_mapping, visual_state
from app.importer.xml_edit import CellMapper, _inner, _set_points, apply_resolved_xml, load_xml_context, plain_label
from app.schemas.api import ApiException, ErrorCode
from app.schemas.graph import Geometry, GraphDocument
from app.services.drawio_tools import model_xml, native_file
from app.services.drawing_checks import (
    check_constraints, check_official_semantics, check_style, geometry, overlap, quality, waypoints,
)
from app.services.drawing_plan import DrawingPlan, fixed_slots
from app.services.graph_presentation import graph_presentation
from app.services.materials import catalog_version, normalize_devices
from app.services.mcp import REVISION, failed, request_id, tool_calls

_EMPTY = b'<mxGraphModel page="0"><root><mxCell id="0" /><mxCell id="1" parent="0" /></root></mxGraphModel>'
_PORT_STYLE = {side + key for side in ("exit", "entry") for key in ("X", "Y", "Dx", "Dy", "Perimeter")}
_TOPOLOGY_TIER = {key: index for index, key in enumerate(("internet", "upstream", "edge_router", "perimeter_security",
    "core", "distribution", "aggregation", "access", "internal_security", "endpoint"))}


@dataclass
class PreparedChange:
    graph: GraphDocument
    xml: bytes
    mapping: dict
    visual: dict
    quality: dict
    diff: dict
    warnings: list[dict]
    page_id: str | None = None


def _constraint_ids(rule) -> set[str]:
    return {rule.source, rule.target} if rule.type == "relativePosition" else set(rule.nodes)


def _groups_with_unknown(parsed, unknown: set[str]) -> set[str]:
    protected = set()
    for ident in unknown:
        parent = parsed.cell_by_id[ident].parent
        while parent and parent not in protected:
            protected.add(parent)
            cell = parsed.cell_by_id.get(parent)
            parent = cell.parent if cell else None
    return protected


def _layout_input(xml: bytes, doc, mapping: dict, max_cells: int, reserved: dict) -> bytes:
    """Orient physical links for ELK from business roles. Final endpoints stay as authored."""
    ctx = load_xml_context(xml, max_cells=max_cells)
    for ident, (width, height) in reserved.items():
        geo = _inner(ctx.cells[mapping[ident]]).find("mxGeometry")
        geo.set("width", str(width))
        geo.set("height", str(height))
    ranks = {node.id: _TOPOLOGY_TIER.get(node.properties.get("networkRole")) for node in doc.nodes}
    reverse = doc.layout.direction in {"UP", "LEFT"}
    for edge in doc.edges:
        source, target = ranks[edge.source], ranks[edge.target]
        physical_reverse = edge.kind == "physical" and source is not None and target is not None and source > target
        if reverse != physical_reverse:
            cell = _inner(ctx.cells[mapping[edge.id]])
            cell.set("source", mapping[edge.target])
            cell.set("target", mapping[edge.source])
    return ET.tostring(ctx.model, encoding="utf-8")


def _adopt_placement(doc, layout, mapping, movable, additions, protected, old, parsed, unknown, *, anchor_global=False,
                     reserved=()):
    objects = {obj.id: obj for obj in [*doc.nodes, *doc.groups]}
    placed = {}
    for ident in movable:
        box = geometry(layout, mapping[ident])
        if box is None:
            raise failed("open_drawio_xml", "官方布局缺少节点位置")
        if ident in reserved:
            size = objects[ident].geometry
            box = box.model_copy(update={"width": size.width, "height": size.height,
                                        "x": box.x + (box.width - size.width) / 2, "y": box.y})
        placed[ident] = box
    if len(placed) > 1 and len({(box.x, box.y) for box in placed.values()}) == 1:
        raise failed("open_drawio_xml", "官方布局未产生可用的位置")
    # New nodes inside an existing drawing use the official placement as a
    # batch. Translate the batch to the insertion area below fixed siblings.
    parent_of = lambda obj: getattr(obj, "groupId", getattr(obj, "parentId", None))
    anchor = next((obj.id for obj in doc.nodes if obj.id in protected), None) if anchor_global else None
    anchor_box = geometry(layout, mapping[anchor]) if anchor else None
    for ident, box in placed.items():
        parent = parent_of(objects[ident])
        while parent is not None and parent in movable:
            parent = parent_of(objects[parent])
        if parent is None:
            target, source = (protected[anchor], anchor_box) if anchor_box else (None, None)
        else:
            target, source = objects[parent].geometry, geometry(layout, mapping[parent])
        if source is not None and target is not None:
            placed[ident] = box.model_copy(update={"x": box.x + target.x - source.x,
                                                  "y": box.y + target.y - source.y})
    siblings = {}
    for ident in additions:
        parent = parent_of(objects[ident])
        if parent not in additions:
            siblings.setdefault(parent, []).append(ident)
    for parent, ids in siblings.items():
        blockers = [obj.geometry for obj in objects.values() if parent_of(obj) == parent and obj.id not in movable
                    and obj.geometry is not None]
        if parent is None:
            blockers.extend(box for cell_id in unknown if (box := geometry(parsed, cell_id)) is not None)
        if not blockers:
            continue
        left = min(placed[ident].x for ident in ids)
        top = min(placed[ident].y for ident in ids)
        dst_x = min(box.x for box in blockers)
        dst_y = max(box.y + box.height for box in blockers) + 36
        for ident in movable:
            ancestor = ident
            while ancestor is not None and ancestor not in ids:
                ancestor = parent_of(objects[ancestor])
            if ancestor in ids:
                box = placed[ident]
                placed[ident] = box.model_copy(update={"x": box.x + dst_x - left, "y": box.y + dst_y - top})
    for ident, box in placed.items():
        objects[ident].geometry = box
    if not old.nodes:
        return
    fixed = [obj for obj in objects.values() if obj.id not in movable and obj.geometry]
    for node in doc.nodes:
        if node.id in movable and any(parent_of(obj) == node.groupId and overlap(node.geometry, obj.geometry) for obj in fixed):
            raise ApiException(ErrorCode.LAYOUT_CONFLICT, "官方布局结果与保留的同组图形重叠", [node.id])


def _use_official_result(candidate, official, mapping, editable_styles, editable_groups, edited_edges, route_ids, tools):
    """Apply only the authorized parts of MCP's output to the draft page."""
    ctx = load_xml_context(candidate, max_cells=tools.max_cells)
    reply = load_xml_context(official, max_cells=tools.max_cells)
    affected = editable_styles | editable_groups | edited_edges | route_ids
    missing = {mapping[ident] for ident in affected} - reply.cells.keys()
    if missing:
        raise ApiException(ErrorCode.TOPOLOGY_MISMATCH, "官方输出缺少图纸对象")
    for ident in editable_styles:
        dest, src = (_inner(part.cells[mapping[ident]]) for part in (ctx, reply))
        style = src.get("style")
        if style is not None:
            dest.set("style", style)
    for ident in editable_groups:
        dest, src = (_inner(part.cells[mapping[ident]]).find("mxGeometry") for part in (ctx, reply))
        # Normalization grows containers to fit their contents. Keep the
        # absolute origin and all unowned geometry attributes.
        if dest is not None and src is not None:
            for attr in ("width", "height"):
                if src.get(attr) is not None:
                    dest.set(attr, src.get(attr))
    for ident in edited_edges | route_ids:
        dest, src = (_inner(part.cells[mapping[ident]]) for part in (ctx, reply))
        if (dest.get("source"), dest.get("target")) != (src.get("source"), src.get("target")):
            raise ApiException(ErrorCode.TOPOLOGY_MISMATCH, "官方路由改变了端点", [ident])
        style = parse_style(src.get("style"))
        if ident in route_ids and style.get("libavoidRouting") != "1":
            raise failed("open_drawio_xml", "官方 libavoid 未返回请求的线路由")
        original_style = parse_style(dest.get("style"))
        for key in _PORT_STYLE:
            if original_style.get(key) != style.get(key):
                raise ApiException(ErrorCode.LAYOUT_CONFLICT, "官方路由改变了固定锚点", [ident])
        if src.get("parent") is not None:
            dest.set("parent", src.get("parent"))
        dest.set("style", src.get("style", ""))
        dest_geo, src_geo = dest.find("mxGeometry"), src.find("mxGeometry")
        if dest_geo is not None and src_geo is not None:
            for point_array in dest_geo.findall("Array[@as='points']"):
                dest_geo.remove(point_array)
            if (points := src_geo.find("Array[@as='points']")) is not None:
                dest_geo.append(deepcopy(points))
    return ET.tostring(ctx.tree.getroot(), encoding="utf-8", xml_declaration=True)


def _apply_elk_paths(candidate, layout, doc, mapping, eligible, tools):
    ctx = load_xml_context(candidate, tools.max_cells)
    for edge in doc.edges:
        if edge.id not in eligible:
            continue
        ident = mapping[edge.id]
        cell = layout.cell_by_id[ident]
        points = waypoints(layout, cell)
        if cell.source != mapping[edge.source]:
            points.reverse()
        _set_points(ctx, _inner(ctx.cells[ident]), [{"x": x, "y": y} for x, y in points])
    return ET.tostring(ctx.tree.getroot(), encoding="utf-8", xml_declaration=True)


def _telecom_legend(candidate, doc, tools):
    ctx = load_xml_context(candidate, tools.max_cells)
    x = min(obj.geometry.x for obj in [*doc.nodes, *doc.groups])
    y = min(obj.geometry.y for obj in [*doc.nodes, *doc.groups]) - 40
    legend = ET.SubElement(ctx.root_el, "mxCell", {"id": "studio-legend", "parent": "1", "vertex": "1",
                           "value": plain_label("数据流（绿色实线）    控制流（红色虚线）"),
                           "style": "text;html=1;align=left;fontSize=11;fontColor=#24374D;aiPlainLabel=1;"})
    ET.SubElement(legend, "mxGeometry", {"x": str(x), "y": str(y), "width": "330", "height": "24", "as": "geometry"})
    return ET.tostring(ctx.tree.getroot(), encoding="utf-8", xml_declaration=True)

def _parallel_ports(candidate, doc, mapping, eligible, tools):
    pairs = defaultdict(list)
    nodes = {node.id: node.geometry for node in doc.nodes}
    for edge in doc.edges:
        if edge.source != edge.target:
            pairs[tuple(sorted((edge.source, edge.target)))].append(edge)
    bundles = [(pair, edges) for pair, edges in pairs.items() if len(edges) > 1 and all(edge.id in eligible for edge in edges)]
    if not bundles:
        return candidate
    ctx = load_xml_context(candidate, tools.max_cells)
    for (source, target), edges in bundles:
        a, b = nodes[source], nodes[target]
        dx = b.x + b.width / 2 - a.x - a.width / 2
        dy = b.y + b.height / 2 - a.y - a.height / 2
        for index, edge in enumerate(edges, 1):
            cell = _inner(ctx.cells[mapping[edge.id]])
            style = cell.get("style", "").rstrip(";") + ";"
            if set(parse_style(style)) & _PORT_STYLE:
                continue
            fraction = round(.25 + .5 * (index - 1) / (len(edges) - 1), 4)
            if abs(dx) >= abs(dy):
                left, right = (int(dx >= 0), fraction), (int(dx < 0), fraction)
            else:
                left, right = (fraction, int(dy >= 0)), (fraction, int(dy < 0))
            if edge.source != source:
                left, right = right, left
            cell.set("style", style + f"exitX={left[0]};exitY={left[1]};entryX={right[0]};entryY={right[1]};")
            if cell.get("value") and (geo := cell.find("mxGeometry")) is not None:
                geo.set("x", str(round((fraction - .5) * 1.6, 4)))
    return ET.tostring(ctx.tree.getroot(), encoding="utf-8", xml_declaration=True)


def _routing_input(candidate, mapping, route_ids, tools):
    ctx = load_xml_context(candidate, tools.max_cells)
    authorized = {mapping[ident] for ident in route_ids}
    removed = {ident for ident, element in ctx.cells.items() if _inner(element).get("edge") == "1" and ident not in authorized}
    for ident, element in ctx.cells.items():
        parent = _inner(element).get("parent")
        while parent and parent not in removed:
            ancestor = ctx.cells.get(parent)
            parent = _inner(ancestor).get("parent") if ancestor is not None else None
        if ident in removed or parent in removed:
            ctx.root_el.remove(element)
    return ET.tostring(ctx.tree.getroot(), encoding="utf-8", xml_declaration=True)


def _improved(previous, candidate) -> bool:
    # Keep hard geometry intact and reject any deterioration in device safety.
    before, after = previous["visualMetrics"], candidate["visualMetrics"]
    critical = ("nodeOverlaps", "groupOverflow", "deviceCrossings")
    keys = (*critical, "lineLabelOverlaps", "edgeCrossings", "sharedSegments")
    if any(before[key] is not None and (after[key] is None or after[key] > before[key]) for key in critical):
        return False
    if before["deviceCrossings"] is not None and after["deviceCrossings"] < before["deviceCrossings"]:
        return True
    if before["implicitPaths"] is not None and after["implicitPaths"] is not None and after["implicitPaths"] < before["implicitPaths"]:
        # First-pass straight chords are only an estimate for edges whose
        # shape is resolved in the editor. Prefer complete official geometry
        # when the measured device and shape checks are no worse.
        return True
    comparable = [key for key in keys if before[key] is not None and after[key] is not None]
    return bool(comparable and all(after[key] <= before[key] for key in comparable)
                and any(after[key] < before[key] for key in comparable))


async def _repair_routes(doc, final_xml, report, mapping, eligible, bindings, warnings, tools):
    """Try the affected links first, followed by one full authorized route pass."""
    repairs = []
    accepted = attempted = 0
    original = report["visualMetrics"]
    hits = {issue["relatedIds"][0] for issue in report["issues"] if issue["code"] == "EDGE_DEVICE_COLLISION"}
    if not eligible or not any(original.get(key) for key in ("deviceCrossings", "edgeCrossings", "sharedSegments")):
        return final_xml, report, repairs
    targets = hits & eligible
    edge_ids = {edge.id for edge in doc.edges}
    for ids in ([targets, eligible] if targets and targets != eligible else [eligible]):
        if repairs and not any(report["visualMetrics"].get(key) for key in ("deviceCrossings", "edgeCrossings", "sharedSegments")):
            break
        attempted += len(ids)
        outcome = {"tool": "open_drawio_xml", "mode": "libavoid", "edgeIds": sorted(ids), "accepted": False}
        try:
            incoming = _routing_input(final_xml, mapping, ids, tools)
            official = await tools.xml(incoming, routing="libavoid")
            subset = {ident: cell for ident, cell in mapping.items() if ident in ids or ident not in edge_ids}
            check_official_semantics(tools.parse(incoming), tools.parse(official), subset)
            candidate = _use_official_result(final_xml, official, mapping, set(), set(), set(), ids, tools)
            before, after = tools.parse(final_xml), tools.parse(candidate)
            check_official_semantics(before, after, mapping)
            check_style(before, after, {mapping[ident] for ident in ids}, {mapping[ident] for ident in ids})
            measured = quality(doc, after, mapping, warnings=warnings, bindings=bindings)
            outcome["visualMetrics"] = measured["visualMetrics"]
            if _improved(report, measured):
                final_xml, report = candidate, measured
                accepted = len(ids)
                outcome["accepted"] = True
        except ApiException as exc:
            if exc.code in {ErrorCode.RENDERER_UNAVAILABLE, ErrorCode.DRAWIO_MCP_TIMEOUT}:
                raise
            outcome["error"] = exc.code
        repairs.append(outcome)
    report["routing"].update(attempted=attempted, accepted=accepted)
    return final_xml, report, repairs


async def _draw(state, baseline, old, new, operations, mapping, previous, *, initial=False,
                scope="local", movable=(), preserve_styles=True, preserve_positions=True, explicit_layout=False):
    started = time.monotonic()
    tools = state.drawing
    tools.mcp.require_ready()
    parsed = tools.parse(baseline)
    unknown = set(parsed.cell_by_id) - set(mapping.values()) - {"0", "1"}
    protected_ancestors = _groups_with_unknown(parsed, unknown)
    normalize_devices(new)
    plan = DrawingPlan.build(new, initial=initial, scope=scope)
    old_objects = {obj.id: obj for obj in [*old.nodes, *old.groups]}
    movable = set(movable)
    edited_layout = explicit_layout or any(op["op"] == "update_layout" for op in operations)
    restyle = not preserve_styles or any(op["op"] == "update_theme" for op in operations)
    changed = {}
    for op in operations:
        changed.setdefault(op["id"], {}).update(op.get("changes") or {})
    if edited_layout and not movable and scope == "local":
        movable.update(ident for rule in new.layout.constraints or () for ident in _constraint_ids(rule))
        if not movable:
            raise ApiException(ErrorCode.SCHEMA_INVALID, "局部布局需要 nodeIds 或布局约束")
    if new.layout.algorithm == "star" and edited_layout and not initial:
        raise ApiException(ErrorCode.LAYOUT_CONFLICT, "星形模板需要完整的创建范围，请通过 Graph JSON 生成候选")
    if restyle and not preserve_styles:
        previous = {section: {ident: mark | {"manualStyleLocked": False} for ident, mark in entries.items()}
                    for section, entries in previous.items() if section in {"nodes", "groups", "edges"}}

    resolved_nodes = {node.id for node in new.nodes if node.id not in old_objects or
                      restyle and not previous.get("nodes", {}).get(node.id, {}).get("manualStyleLocked") or
                      set(changed.get(node.id, {})) & {"style", "properties"}}
    resolved = await graph_presentation(new, state.materials, resolved_nodes)
    precise = initial and plan.mode == "PRECISE"
    if precise:
        slots = fixed_slots(new, plan, resolved)
        for obj in [*new.nodes, *new.groups]:
            obj.geometry = slots[obj.id]
        check_constraints(new)
    for node in new.nodes:
        if node.id not in resolved_nodes and node.id in old_objects:
            resolved["nodes"][node.id]["style"] = parsed.cell_by_id[mapping[node.id]].style or ""
    pins = {ident for rule in new.layout.constraints or () if rule.type == "preservePosition" for ident in rule.nodes}
    protected = {}
    missing = set()
    layout_ids = set()
    changed_groups = set()
    for section in ("groups", "nodes"):
        for obj in getattr(new, section):
            prior = old_objects.get(obj.id)
            mark = previous.get(section, {}).get(obj.id, {})
            fixed = obj.id in pins or mapping.get(obj.id) in protected_ancestors or obj.manualLocked or (
                prior and prior.manualLocked) or mark.get("positionSource") == "manual"
            if fixed:
                if not preserve_positions and edited_layout:
                    raise ApiException(ErrorCode.LOCKED_POSITION_CHANGED, "布局须保留手工位置锁定", [obj.id])
                if prior and prior.geometry != obj.geometry or obj.geometry is None:
                    raise ApiException(ErrorCode.LOCKED_POSITION_CHANGED, "受保护的位置需要保留已有几何", [obj.id])
                protected[obj.id] = obj.geometry
            elif (initial and not precise) or (edited_layout and (scope == "global" or obj.id in movable)):
                layout_ids.add(obj.id)
            if section == "groups" and (prior is None or prior.geometry != obj.geometry or obj.id in layout_ids):
                changed_groups.add(obj.id)
            if obj.geometry is None:
                if prior is not None or initial and new.layout.algorithm == "manual":
                    raise ApiException(ErrorCode.LAYOUT_CONFLICT, "请为对象提供完整坐标", [obj.id])
                entry = resolved[section][obj.id]
                obj.geometry = Geometry(x=0, y=0, width=entry["width"], height=entry["height"])
                layout_ids.add(obj.id)
                missing.add(obj.id)

    def edit_candidate():
        mapper = CellMapper(mapping, old)
        xml, _ = apply_resolved_xml(load_xml_context(baseline, max_cells=tools.max_cells), old, new,
                                    resolved, mapper, operations, previous, restyle=restyle)
        return xml, cell_mapping(new, mapper.map)

    candidate, new_mapping = edit_candidate()
    layout = None
    if layout_ids:
        reserved = {node.id: (max(node.geometry.width, resolved["nodes"][node.id]["labelReserve"]), node.geometry.height + 18)
                    for node in new.nodes if initial and resolved["nodes"][node.id].get("labelReserve")}
        layout_input = _layout_input(candidate, new, new_mapping, tools.max_cells, reserved)
        direction = "horizontal" if new.layout.direction in {"RIGHT", "LEFT"} else "vertical"
        layout = tools.parse(await tools.xml(layout_input, postLayout="elk", direction=direction))
        check_official_semantics(tools.parse(layout_input), layout, new_mapping)
        _adopt_placement(new, layout, new_mapping, layout_ids, set() if initial else missing,
                         protected, old, parsed, unknown, anchor_global=edited_layout and scope == "global",
                         reserved=reserved)
        candidate, new_mapping = edit_candidate()
    moved = {obj.id for obj in new.nodes if obj.id not in old_objects or obj.geometry != old_objects[obj.id].geometry}
    old_edges = {edge.id: edge for edge in old.edges}
    edited_edges, route_ids = set(), set()
    manual_paths, manual_points = set(), {}
    for edge in new.edges:
        existing = old_edges.get(edge.id)
        mark = previous.get("edges", {}).get(edge.id, {})
        fields = changed.get(edge.id, {})
        if existing and mark.get("pathSource") == "manual" and "waypoints" not in fields:
            manual_paths.add(edge.id)
            manual_points[edge.id] = waypoints(parsed, parsed.cell_by_id[mapping[edge.id]])
        if existing and mark.get("manualStyleLocked"):
            continue
        if existing is None or restyle or {edge.source, edge.target} & moved or set(fields) & {"source", "target", "style", "waypoints"}:
            if edge.id not in manual_paths and not edge.waypoints:
                edited_edges.add(edge.id)
                if resolved["edges"][edge.id]["orthogonal"] and edge.source != edge.target:
                    route_ids.add(edge.id)

    legend = initial and resolved["theme"]["id"] == "telecom" and {"dataflow", "control"} <= {edge.kind for edge in new.edges}
    if legend:
        candidate = _telecom_legend(candidate, new, tools)
    if initial and layout:
        candidate = _apply_elk_paths(candidate, layout, new, new_mapping, route_ids, tools)
    parallel_candidate = _parallel_ports(candidate, new, new_mapping, edited_edges, tools)
    if parallel_candidate != candidate:
        # ELK's old bends do not use the new visual anchors. Use the editor
        # path between those anchors before measuring and selecting a route.
        context = load_xml_context(parallel_candidate, tools.max_cells)
        plain = tools.parse(candidate)
        for ident in edited_edges:
            source = plain.cell_by_id[new_mapping[ident]]
            cell = _inner(context.cells[new_mapping[ident]])
            if source.style != cell.get("style"):
                _set_points(context, cell, [])
        candidate = ET.tostring(context.tree.getroot(), encoding="utf-8", xml_declaration=True)
    for obj in [*new.nodes, *new.groups]:
        prior = old_objects.get(obj.id)
        parent = getattr(obj, "groupId", getattr(obj, "parentId", None))
        if parent and (prior is None or obj.geometry != prior.geometry):
            changed_groups.add(parent)
    parents = {group.id: group.parentId for group in new.groups}
    for ident in tuple(changed_groups):
        while (ident := parents.get(ident)) is not None and ident not in changed_groups:
            changed_groups.add(ident)
    editable_styles = {ident for ident in resolved_nodes if ident not in old_objects or restyle or "style" in changed.get(ident, {})}
    if initial and layout and not legend:
        final_xml = candidate
    else:
        # The official normalizer can touch other cells. Adopt only fields
        # owned by the edit, and keep the authored bounds of precise templates.
        official = await tools.xml(candidate)
        before, result = tools.parse(candidate), tools.parse(official)
        check_official_semantics(before, result, new_mapping)
        check_style(before, result, {new_mapping[ident] for ident in editable_styles | edited_edges}, set())
        final_xml = _use_official_result(candidate, official, new_mapping, editable_styles,
                                         (changed_groups - protected.keys()) if not precise else set(),
                                         set(), set(), tools)
    after = tools.parse(final_xml)
    for obj in [*new.nodes, *new.groups]:
        actual = geometry(after, new_mapping[obj.id])
        if actual is None:
            raise ApiException(ErrorCode.LAYOUT_CONFLICT, "图形缺少可用的绝对几何", [obj.id])
        if obj.id in protected and actual != protected[obj.id]:
            raise ApiException(ErrorCode.LOCKED_POSITION_CHANGED, "官方修改触及受保护的坐标", [obj.id])
        if precise and any(abs(getattr(actual, key) - getattr(obj.geometry, key)) > .01
                           for key in ("x", "y", "width", "height")):
            raise ApiException(ErrorCode.LAYOUT_CONFLICT, "输出坐标偏离精确布局", [obj.id])
        obj.geometry = actual
        parent_id = getattr(obj, "groupId", getattr(obj, "parentId", None))
        if parent_id in protected and (obj.id in moved or obj.id in changed_groups):
            outer = protected[parent_id]
            if actual.x < outer.x or actual.y < outer.y or actual.x + actual.width > outer.x + outer.width or actual.y + actual.height > outer.y + outer.height:
                raise ApiException(ErrorCode.LAYOUT_CONFLICT, "新增或移动对象超出受保护分组", [obj.id, parent_id])
    for ident, points in manual_points.items():
        actual = waypoints(after, after.cell_by_id[new_mapping[ident]])
        if len(actual) != len(points) or any(abs(x - u) > 1e-6 or abs(y - v) > 1e-6 for (x, y), (u, v) in zip(actual, points)):
            raise ApiException(ErrorCode.LOCKED_WAYPOINT_CHANGED, "修改触及手工折点", [ident])
    for ident in unknown:
        if ident not in after.cell_by_id or parsed.cell_by_id[ident].raw_xml != after.cell_by_id[ident].raw_xml:
            raise ApiException(ErrorCode.UNKNOWN_CELL_LOSS, "修改改变了未知对象", [ident])
    if initial or edited_layout or missing:
        check_constraints(new)
    bindings = {ident: item["binding"] for ident, item in resolved["nodes"].items() if "binding" in item}
    report = quality(new, after, new_mapping, warnings=resolved["warnings"], bindings=bindings)
    if precise and report["visualMetrics"]["groupOverflow"]:
        raise ApiException(ErrorCode.LAYOUT_CONFLICT, "精确布局对象超出指定分区",
                           {"violations": [issue for issue in report["issues"] if issue["code"] == "GROUP_OVERFLOW"]})
    first_metrics = report["visualMetrics"]
    final_xml, report, repairs = await _repair_routes(new, final_xml, report, new_mapping, route_ids, bindings,
                                                     resolved["warnings"], tools)
    after = tools.parse(final_xml)
    report.update(jobId=request_id.get(), upstreamCommit=REVISION, plan=plan.report(resolved["theme"]["id"]),
                  topologyDiff=[], hardConstraintViolations=[], shapeBindings=bindings,
                  shapeSummary={name: sum(item["status"] == name for item in bindings.values())
                                for name in sorted({item["status"] for item in bindings.values()})},
                  firstVisualMetrics=first_metrics, repairHistory=repairs,
                  decorations=[{"cellId": "studio-legend", "role": "legend"}] if legend else [],
                  status="DELIVERED_WITH_WARNINGS" if report["issues"] else "DELIVERED",
                  stages=["PLAN_READY", "MCP_RUNNING", "VALIDATING", *(["REPAIRING"] if repairs else [])],
                  durationMs=round((time.monotonic() - started) * 1000))
    diff = diff_graphs(old, new)
    if edited_layout and old.layout != new.layout:
        diff.layoutChanged.append({"from": old.layout.model_dump(exclude_none=True), "to": new.layout.model_dump(exclude_none=True)})
    if old.appearance != new.appearance:
        diff.appearanceChanged.append({"from": old.appearance.model_dump(exclude_none=True) if old.appearance else {},
                                       "to": new.appearance.model_dump(exclude_none=True) if new.appearance else {}})
    visual = visual_state(new, after, new_mapping, previous=previous, prior_xml=parsed, prior_mapping=mapping,
                          operations=operations, diff=diff)
    visual["themeId"] = resolved["theme"]["id"]
    visual["catalogVersion"] = catalog_version()
    return PreparedChange(new, final_xml, new_mapping, visual, report, diff.to_payload(), resolved["warnings"])


async def create_drawing(state, doc: GraphDocument) -> PreparedChange:
    baseline = doc.model_copy(update={"nodes": [], "groups": [], "edges": []}, deep=True)
    try:
        async with asyncio.timeout(max(45, 2 * state.mcp.timeout)):
            prepared = await _draw(state, _EMPTY, baseline, doc, [], {}, {}, initial=True)
    except TimeoutError as exc:
        raise ApiException(ErrorCode.DRAWIO_MCP_TIMEOUT, "绘图超过任务时限") from exc
    prepared.xml = native_file(model_xml(prepared.xml, state.drawing.limit), doc.name)
    state.drawing.parse(prepared.xml)
    _finalize_report(prepared)
    return prepared


async def prepare_change(state, diagram_id: str, version: int, old: GraphDocument, new: GraphDocument,
                         operations: list, **options) -> PreparedChange:
    store = state.version_store
    original, _ = store.read_drawio(diagram_id, version)
    manifest = store.read_manifest(diagram_id, version)
    page_id = manifest.get("pageId")
    page = await state.drawing.read_page(original, page_id)
    baseline = page.selected.xml if page.selected else original
    mapping = cell_mapping(old, manifest.get("cellMapping"))
    parsed = state.drawing.parse(page.model)
    previous = store.read_artifact(diagram_id, version, "visual-state") or visual_state(
        old, parsed, mapping, prior_xml=parsed, prior_mapping=mapping)
    prepared = await _draw(state, baseline, old, new, operations, mapping, previous, **options)
    prepared.xml = await state.drawing.write_page(original, page, prepared.xml)
    prepared.page_id = page_id
    _finalize_report(prepared)
    return prepared


def _finalize_report(prepared: PreparedChange) -> None:
    prepared.quality.update(artifactHash=hashlib.sha256(prepared.xml).hexdigest(), toolCalls=list(tool_calls.get() or ()))
