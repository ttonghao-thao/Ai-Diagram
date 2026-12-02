"""Internal instructions for one official drawing operation."""
from __future__ import annotations

import hashlib
from collections import defaultdict
from dataclasses import dataclass
from math import cos, sin, tau

from app.schemas.api import ApiException, ErrorCode
from app.schemas.graph import Geometry, GraphDocument

_SITE_FRAMES = {
    "central_site": (48, 360, 1030, 615), "platform_zone": (75, 420, 540, 515),
    "library_zone": (655, 420, 390, 515), "edge_site": (1110, 420, 390, 515),
    "expansion_site": (1530, 420, 540, 515),
}
_SITE_ROWS = (
    (90, {"provider_a": 150, "provider_b": 415, "provider_c": 680, "backbone_a": 990, "backbone_b": 1360, "management": 1750}),
    (245, {"router_a": 250, "router_b": 480}),
    (510, {"firewall_a": 215, "firewall_b": 475, "library_a": 760, "library_b": 935,
           "edge_a": 1210, "edge_b": 1390, "expansion_a": 1675, "expansion_b": 1925}),
    (655, {"platform_a": 215, "platform_b": 475}),
    (820, {"platform_servers_a": 165, "platform_servers_b": 345, "platform_servers_c": 525,
           "content_storage": 755, "content_servers": 940, "cache_servers": 1210, "edge_storage": 1390,
           "live_servers": 1620, "monitor_servers": 1800, "live_matrix": 1980}),
)
_NETWORK_ROWS = ("internet", "upstream", "edge_router", "perimeter_security", "core", "distribution",
                 "aggregation", "access", "internal_security", "endpoint")
_KIND_ROW = {"cloud": "internet", "router": "edge_router", "firewall": "perimeter_security",
             "switch": "core", "server": "endpoint", "vm": "endpoint", "database": "endpoint", "client": "endpoint"}
_IPTV_ROWS = ("external", "primary", "backup", "city", "terminal")


@dataclass(frozen=True)
class DrawingPlan:
    operation: str
    mode: str
    direction: str
    template_id: str | None
    semantic_revision: str
    scope: str
    constraints: tuple

    @classmethod
    def build(cls, doc: GraphDocument, *, initial: bool, scope: str) -> DrawingPlan:
        layout = doc.layout
        precise = (layout.templateId or layout.algorithm in {"manual", "star"} or layout.constraints or
                   (initial and any(obj.geometry for obj in [*doc.nodes, *doc.groups])))
        template = layout.templateId
        if template is None and layout.algorithm == "star":
            template = "radial"
        if template is None and initial and layout.algorithm != "manual" and layout.constraints:
            template = "three-sites" if {group.id for group in doc.groups} == {
                "central_site", "platform_zone", "library_zone", "edge_site", "expansion_site",
            } else "network-hierarchy" if doc.groups or not any(
                rule.type in {"sameRank", "align", "order"} for rule in layout.constraints) else "fanout"
        return cls("CREATE" if initial else "EDIT", "PRECISE" if precise else "AUTO", layout.direction, template,
                   hashlib.sha256(doc.model_dump_json(exclude_none=True).encode()).hexdigest(),
                   "new_diagram" if initial else scope, tuple(layout.constraints or ()))

    def report(self, profile: str) -> dict:
        return {"operation": self.operation, "layoutMode": self.mode, "direction": self.direction,
                "templateId": self.template_id, "semanticRevision": self.semantic_revision,
                "scope": self.scope, "appearance": profile,
                "constraints": [rule.model_dump(exclude_none=True) for rule in self.constraints]}


def _slot_error(template, doc, message: str, ids=None):
    raise ApiException(ErrorCode.LAYOUT_CONFLICT, message,
                       {"templateId": template, "relatedIds": list(ids or (node.id for node in doc.nodes))[:30]})


def _ordered(ids, constraints, axis):
    ids = list(ids)
    # A complete order is a direct mapping to slots. Other constraints are
    # verified against the result and can require an explicit placement.
    for rule in constraints:
        if rule.type == "order" and rule.axis == axis and set(rule.nodes) == set(ids):
            return list(rule.nodes)
    return ids


def _star(doc, plan):
    ids = {node.id for node in doc.nodes}
    neighbors = defaultdict(set)
    for edge in doc.edges:
        neighbors[edge.source].add(edge.target)
        neighbors[edge.target].add(edge.source)
    candidates = [node.id for node in doc.nodes if neighbors[node.id] == ids - {node.id}]
    center = doc.layout.centerNodeId
    if center is None and len(candidates) == 1:
        center = candidates[0]
    if center is None and len(candidates) == 2 and len(ids) == 2:
        center = doc.edges[0].source
    if center not in candidates or any(neighbors[ident] != {center} for ident in ids - {center}):
        return None, []
    peers = _ordered((node.id for node in doc.nodes if node.id != center), plan.constraints,
                     "y" if plan.direction in {"RIGHT", "LEFT"} else "x")
    return center, peers


def fixed_slots(doc: GraphDocument, plan: DrawingPlan, presentation: dict) -> dict[str, Geometry]:
    """Instantiate the approved slots and keep endpoints and containment in Graph."""
    template = plan.template_id
    objects = [*doc.nodes, *doc.groups]
    if template is None:
        if any(obj.geometry is None for obj in objects):
            _slot_error(template, doc, "请为每个对象指定坐标，或选择适用的精确布局模板",
                        [obj.id for obj in objects if obj.geometry is None])
        return {obj.id: obj.geometry for obj in objects}
    frames = {}
    slots = {}

    if template == "three-sites":
        frames = _SITE_FRAMES.copy()
        slots = {ident: (x, y) for y, row in _SITE_ROWS for ident, x in row.items()}
        if set(slots) != {node.id for node in doc.nodes} or set(frames) != {group.id for group in doc.groups}:
            _slot_error(template, doc, "三机房模板需要匹配 28 个设备槽位和 5 个分区")
    elif template in {"fanout", "radial"}:
        if doc.groups:
            _slot_error(template, doc, "星形和扇出模板使用同一画布上的设备")
        center, peers = _star(doc, plan)
        if center is None and template == "fanout" and doc.layout.algorithm != "star" and len(doc.nodes) <= 6:
            row = next((rule.nodes for rule in plan.constraints if
                        rule.type == "align" and rule.axis == "y" or rule.type == "sameRank" and plan.direction in {"UP", "DOWN"}), [])
            if not row:
                row = next((rule.nodes for rule in plan.constraints if rule.type == "order" and rule.axis == "x"), [])
            if {node.id for node in doc.nodes} == set(row):
                peers = _ordered(row, plan.constraints, "x")
        if not peers or len(peers) > 8:
            _slot_error(template, doc, "模板需一个中心及最多 8 个直接相连的设备，或一组明确的同排设备")
        x_mid, y_mid = 780, 400
        if center is not None:
            slots[center] = (x_mid, y_mid)
        for i, ident in enumerate(peers):
            offset = (i - (len(peers) - 1) / 2) * 174
            if template == "radial":
                angle = tau * i / len(peers)
                slots[ident] = (x_mid + 290 * cos(angle), y_mid + 210 * sin(angle))
            elif plan.direction in {"UP", "DOWN"} or center is None:
                slots[ident] = (x_mid + offset, y_mid + (-168 if plan.direction == "UP" else 168))
            else:
                slots[ident] = (x_mid + (-215 if plan.direction == "LEFT" else 215), y_mid + offset)
    else:
        rows = defaultdict(list)
        row_names = _NETWORK_ROWS
        if template == "dual-core":
            row_names = ("core", "access")
        if template == "iptv":
            row_names = _IPTV_ROWS
        for node in doc.nodes:
            role = node.properties.get("networkRole") or _KIND_ROW.get(node.kind)
            if role not in row_names:
                _slot_error(template, doc, "模板中缺少该设备角色的槽位", [node.id])
            rows[role].append(node.id)
        if template == "dual-core" and any(len(rows[role]) != 2 for role in row_names):
            _slot_error(template, doc, "双核心模板固定包含 2 个核心和 2 个接入设备")
        if template == "iptv" and (len(rows["primary"]) != 1 or len(rows["backup"]) != 1):
            _slot_error(template, doc, "IPTV 模板需要分别指定主平台和备平台")
        horizontal = plan.direction in {"LEFT", "RIGHT"}
        sign = -1 if plan.direction in {"LEFT", "UP"} else 1
        for row, ids in enumerate(rows[role] for role in row_names if rows[role]):
            if len(ids) > 8:
                _slot_error(template, doc, "同层设备超过模板的 8 槽容量", ids)
            ids = _ordered(ids, plan.constraints, "y" if horizontal else "x")
            for column, ident in enumerate(ids):
                spacing = 224 if any(group.parentId for group in doc.groups) else 164
                primary = 1200 + row * spacing * sign
                secondary = 740 + (column - (len(ids) - 1) / 2) * 174
                slots[ident] = (primary, secondary) if horizontal else (secondary, primary)

    boxes = {}
    for node in doc.nodes:
        width = presentation["nodes"][node.id]["width"]
        height = presentation["nodes"][node.id]["height"]
        if node.geometry:
            width, height = node.geometry.width, node.geometry.height
        x, y = slots[node.id]
        boxes[node.id] = Geometry(x=x - width / 2, y=y - height / 2, width=width, height=height)
    for group in sorted(doc.groups, key=lambda item: item.parentId is not None, reverse=True):
        if group.id in frames:
            x, y, width, height = frames[group.id]
        else:
            children = [child.id for child in doc.groups if child.parentId == group.id]
            members = [boxes[node.id] for node in doc.nodes if node.groupId == group.id]
            members.extend(boxes[child] for child in children if child in boxes)
            ranks = {slots[node.id][0 if plan.direction in {"LEFT", "RIGHT"} else 1] for node in doc.nodes
                     if node.groupId == group.id}
            if not members or len(ranks) > 1 or any(child not in boxes for child in children):
                _slot_error(template, doc, "此模板分区需要同层成员或已定位的子分区，请给出明确分区坐标", [group.id])
            x, y = min(box.x for box in members) - 30, min(box.y for box in members) - 50
            width, height = max(box.x + box.width for box in members) - x + 30, max(box.y + box.height for box in members) - y + 38
        boxes[group.id] = Geometry(x=x, y=y, width=width, height=height)
    for obj in objects:
        if obj.geometry and obj.geometry != boxes[obj.id]:
            _slot_error(template, doc, "明确坐标与模板槽位冲突", [obj.id])
    return boxes
