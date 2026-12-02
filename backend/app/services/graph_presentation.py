"""Map Studio graph semantics and user styles to the official XML tool input."""
from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import quote

from app.importer.xml_edit import plain_label
from app.schemas.api import ApiException, ErrorCode
from app.services.materials import BAD_VALUE, MaterialService, _decode_svg_uri, svg_dimensions, theme_catalog

_GROUP = ("swimlane;html=1;startSize=32;horizontal=1;rounded=1;align=left;spacingLeft=10;"
          "fillColor=#F4F7FA;strokeColor=#9DB4C8;fontColor=#33506B;")
_STYLE_KEYS = frozenset((
    "align aspect dashed dashPattern opacity fillColor fillOpacity fontColor fontSize fontStyle fontFamily "
    "gradientColor html labelBackgroundColor labelBorderColor labelPosition labelWidth rounded rotation shadow "
    "spacing spacingTop spacingBottom spacingLeft spacingRight strokeColor strokeOpacity strokeWidth verticalAlign "
    "verticalLabelPosition whiteSpace startSize horizontal swimlaneFillColor startArrow endArrow startFill endFill "
    "entryX entryY exitX exitY entryDx entryDy exitDx exitDy entryPerimeter exitPerimeter"
).split())
_STANDARD_SHAPES = {"rectangle", "ellipse", "rhombus", "process", "cylinder3", "hexagon", "cloud"}
_EDGE_STYLES = {"none", "orthogonalEdgeStyle", "segmentEdgeStyle", "elbowEdgeStyle"}
_EDGE_NAMES = {"physical": "物理连接", "logical": "逻辑连接", "dataflow": "数据流", "control": "控制", "dependency": "依赖"}
_EDGE_COLOURS = {"physical": "#536D83", "logical": "#6C8EBF", "dataflow": "#4A7E53", "control": "#B85450", "dependency": "#8A8A8A"}
_TOKEN = re.compile(r"[\w#., +%()-]{1,100}\Z")
_STANDARD_ICON_NAMES = {"service": "Rounded Rectangle", "database": "Cylinder"}
_FONT = "Arial, Microsoft YaHei, PingFang SC, sans-serif"
_METADATA_STYLES = {"sourcePort": "aiSourcePort", "targetPort": "aiTargetPort", "bandwidth": "aiBandwidth"}


@dataclass(frozen=True)
class StyleProfile:
    settings: dict

    @property
    def family(self) -> str:
        return self.settings["iconLibrary"]

    def dimensions(self, width: float, height: float) -> tuple[float, float]:
        if self.family == "business":
            return 120, 58
        limit = self.settings["node"].get("iconSize", 72)
        scale = limit / max(width, height)
        return round(width * scale, 2), round(height * scale, 2)


def _drawing_safe(asset: dict) -> bool:
    return bool(asset["usable"] and (asset.get("svg") or not BAD_VALUE.search(asset["style"])))


def estimated_label_width(label: str, font: float) -> float:
    return max((sum(1 if ord(ch) > 255 else .56 for ch in line) for line in label.splitlines()), default=1) * font


def _binding(asset, status, query, results, cached=False):
    return {"status": status, "query": query, "cached": cached,
            "candidates": [row["id"] for row in results], "id": asset["id"] if asset else None,
            "title": asset["name"] if asset else None, "family": asset["library"] if asset else None,
            "style": asset["style"] if asset and not asset.get("svg") else None,
            "w": asset["nativeWidth"] if asset else None, "h": asset["nativeHeight"] if asset else None}


def _style(base: str, additions: dict) -> str:
    return base + "".join(f"{key}={int(value) if isinstance(value, bool) else value};" for key, value in additions.items())


def _overrides(style: dict) -> dict:
    return {key: value for key, value in style.items() if key in _STYLE_KEYS
            and (not isinstance(value, str) or _TOKEN.fullmatch(value))}


def _semantic_token(value: str) -> str:
    return re.sub(r"[;=\s\x00-\x1f\x7f]+", "-", value)[:100]


def theme_for(doc) -> dict:
    default = "cisco" if doc.diagramType == "network_topology" else "business"
    key = (doc.appearance.themeId if doc.appearance else None) or doc.metadata.get("iconTheme") or default
    key = "cisco" if key == "cisco-classic" else key
    theme = theme_catalog().get(key)
    if theme is None:
        raise ApiException(ErrorCode.MATERIAL_NOT_FOUND, "主题不存在", {"themeId": key})
    return theme


async def graph_presentation(doc, materials: MaterialService, node_ids: set[str]) -> dict:
    theme = theme_for(doc)
    preferences = materials.preferences().get("mappings", {})
    warnings = []
    nodes = {}
    for node in doc.nodes:
        if node.id not in node_ids:
            nodes[node.id] = {"style": "", "width": 100, "height": 56}
            continue
        theme_id = node.style.get("iconTheme")
        local = theme_catalog().get("cisco" if theme_id == "cisco-classic" else theme_id, theme)
        profile = StyleProfile(local)
        device = node.properties.get("deviceType") or node.kind
        selected = node.style.get("shapeId")
        shape = node.style.get("shape")
        standard_shape = isinstance(shape, str) and shape in _STANDARD_SHAPES
        if selected is None and isinstance(shape, str) and shape.startswith("mxgraph."):
            selected = shape
        inline = node.style.get("icon")
        preferred = preferences.get(device)
        asset = svg = query = None
        results = []
        cached = False
        status = "standard" if standard_shape else "fallback"
        if selected is not None:
            if not isinstance(selected, str):
                raise ApiException(ErrorCode.SCHEMA_INVALID, "图标 ID 必须是字符串", [node.id])
            try:
                asset = materials.get(selected)
            except ApiException as exc:
                if exc.code != ErrorCode.MATERIAL_NOT_FOUND:
                    raise
                raise ApiException(ErrorCode.SHAPE_CONFIRMATION_REQUIRED, "指定图标无法解析，请从素材库重新选择",
                                   {"relatedIds": [node.id]}) from exc
            if not _drawing_safe(asset):
                raise ApiException(ErrorCode.DRAWIO_UNSUPPORTED_CONTENT, "指定素材无法作为安全的单设备图形使用", [node.id])
            status = "selected"
        elif isinstance(inline, str):
            svg = _decode_svg_uri(inline)
            status = "selected"
        elif not standard_shape and preferred:
            asset = materials.get(preferred)
            if not _drawing_safe(asset):
                raise ApiException(ErrorCode.DRAWIO_UNSUPPORTED_CONTENT, "偏好素材无法作为单设备图形使用", [node.id])
            status = "preferred"
        elif not standard_shape:
            explicit_hint = node.style.get("iconHint")
            base = theme_catalog().get(local.get("baseTheme"), {})
            base_devices = base.get("devices", {}) if base.get("iconLibrary") == profile.family else {}
            hint = (local["devices"].get(device) or local["devices"].get(node.kind)
                    or base_devices.get(device) or base_devices.get(node.kind)) if not explicit_hint else None
            standard = (_STANDARD_ICON_NAMES.get(node.kind, "Rectangle")
                        if profile.family == "business" or doc.diagramType == "business_architecture" and node.kind == "service"
                        else None)
            if explicit_hint:
                if not isinstance(explicit_hint, str) or len(explicit_hint) > 120:
                    raise ApiException(ErrorCode.SCHEMA_INVALID, "图标描述超出支持范围", [node.id])
                explicit_hint = explicit_hint.strip()
                prefix = explicit_hint.split(" ", 1)[0].casefold()
                named_family = prefix if prefix in {t["iconLibrary"] for t in theme_catalog().values()} else None
                query = explicit_hint if named_family else f"{profile.family} {explicit_hint}"
                standard = None
            elif hint and not standard:
                try:
                    query = materials.official_keyword(hint)
                except ApiException as exc:
                    if exc.code != ErrorCode.MATERIAL_NOT_FOUND:
                        raise
                    query = str(device).replace("_", " ")
            elif standard:
                query = standard
            else:
                query = f"{profile.family} {str(device).replace('_', ' ')}"
            results, cached = await materials.drawing_shapes(query)
            results = [row for row in results if _drawing_safe(row)]
            if explicit_hint:
                def matching(rows):
                    return [row for row in rows if explicit_hint.casefold() == row["id"].casefold() or
                            row["library"] == (named_family or profile.family) and explicit_hint.casefold() in
                            {row["name"].casefold(), f'{row["library"]} {row["name"]}'.casefold()}]

                matches = matching(results)
                if not matches:
                    extra, extra_cached = await materials.drawing_shapes(query, 50)
                    matches = matching(row for row in extra if _drawing_safe(row))
                    cached = cached and extra_cached
                    results = [*results, *matches]
                if len(matches) != 1:
                    raise ApiException(ErrorCode.SHAPE_CONFIRMATION_REQUIRED, "请从官方候选中明确指定图标",
                                       {"relatedIds": [node.id], "candidates": [{"id": row["id"], "title": row["name"]}
                                                                             for row in results]})
                asset, status = matches[0], "selected"
            elif standard:
                asset = next((row for row in results if row["library"] == "drawio" and row["name"] == standard), None)
                status = "standard"
            elif hint:
                asset = next((row for row in results if row["id"] == hint), None)
                if asset is None:
                    extra, extra_cached = await materials.drawing_shapes(query, 50)
                    asset = next((row for row in extra if row["id"] == hint and _drawing_safe(row)), None)
                    if asset:
                        results = [*results, asset]
                    cached = cached and extra_cached
                status = "matched" if asset else "fallback"
        if asset and asset.get("svg"):
            svg = asset["svg"].encode()
        width, height = 100, 56
        base = "rounded=1;fillColor=#E8F0F8;strokeColor=#6881A0;"
        if svg is not None:
            w, h = svg_dimensions(svg)
            width, height = 90 * w / max(w, h), 90 * h / max(w, h)
            base = "shape=image;aspect=fixed;image=data:image/svg+xml," + quote(svg, safe="") + ";"
            base += "verticalLabelPosition=bottom;verticalAlign=top;align=center;"
        elif asset:
            base = asset["style"]
            width, height = profile.dimensions(asset["defaultWidth"], asset["defaultHeight"])
        elif standard_shape:
            base = _style(base, {"shape": shape})
        elif status == "fallback":
            warnings.append({"code": "SHAPE_FALLBACK", "message": "官方候选无适配图标，采用原生矩形", "relatedIds": [node.id]})
        props = {"aiKind": node.kind, "aiDeviceType": node.properties.get("deviceType"),
                 "aiNetworkRole": node.properties.get("networkRole"), "aiShapeId": asset["id"] if asset else None}
        icon_label = ({"verticalLabelPosition": "bottom", "verticalAlign": "top", "align": "center",
                       "labelWidth": max(130, round(width)), "spacingTop": 3} if asset and asset["library"] != "drawio" else {})
        style = _style(base, {"fontFamily": _FONT, "fontSize": local["node"]["fontSize"], "fontColor": local["node"]["fontColor"],
                              **icon_label,
                              "whiteSpace": "wrap"} | _overrides(node.style) | {"html": 1, "aiPlainLabel": 1} |
                       {key: _semantic_token(value) for key, value in props.items() if isinstance(value, str)})
        nodes[node.id] = {"style": style, "width": width, "height": height,
                          "binding": _binding(asset, status, query, results, cached),
                          "labelReserve": min(130, estimated_label_width(node.label, local["node"]["fontSize"])) + 16
                          if icon_label else 0}

    groups = {group.id: {"style": _style(_GROUP, theme["group"]["style"] | _overrides(group.style) |
                                    {"html": 1, "aiKind": "group", "aiPlainLabel": 1, "fontFamily": _FONT}), "width": 160, "height": 100}
              for group in doc.groups}
    if doc.appearance and doc.appearance.showGroups is False:
        for entry in groups.values():
            entry["style"] += "strokeColor=none;fillColor=none;swimlaneFillColor=none;fontColor=none;"
    edges = {}
    mode = (doc.appearance.edgeRouting if doc.appearance else None) or theme["edge"]["routing"]
    labels = (doc.appearance.edgeLabelPolicy if doc.appearance else None) or theme["edge"]["labelPolicy"]
    arrows = (doc.appearance.edgeArrowPolicy if doc.appearance else None) or theme["edge"]["arrowPolicy"]
    for edge in doc.edges:
        start = arrows == "semantic" and edge.kind != "physical" and edge.direction == "bidirectional"
        end = arrows == "semantic" and edge.kind != "physical" and edge.direction != "undirected"
        values = {"strokeColor": _EDGE_COLOURS[edge.kind], "strokeWidth": 1.2}
        if edge.kind in {"logical", "control", "dependency"}:
            values["dashed"] = 1
        routing = "orthogonalEdgeStyle" if mode != "straight" else "none"
        if edge.style.get("edgeStyle") in _EDGE_STYLES:
            routing = edge.style["edgeStyle"]
        label = "\n".join(filter(None, (edge.label, edge.bandwidth))) or (_EDGE_NAMES[edge.kind] if labels == "all" else "")
        semantic = {key: quote(getattr(edge, name), safe="") for name, key in _METADATA_STYLES.items()
                    if getattr(edge, name)}
        if edge.label and labels == "hidden":
            semantic["aiHiddenLabel"] = quote(edge.label, safe="")
        style = _style("", values | theme["edge"]["style"] | {
            "edgeStyle": routing, "html": 1, "rounded": 0, "aiPlainLabel": 1,
            "startArrow": "block" if start else "none", "startFill": int(start),
            "endArrow": "block" if end else "none", "endFill": int(end),
            "fontFamily": _FONT, "fontSize": 11,
        } | _overrides(edge.style) | {
            "aiKind": edge.kind, "aiDirection": edge.direction,
        } | semantic)
        edges[edge.id] = {"style": style, "orthogonal": routing == "orthogonalEdgeStyle",
                          "value": plain_label(label if labels != "hidden" else ""),
                          "waypoints": [point.model_dump() for point in edge.waypoints or ()]}
    return {"nodes": nodes, "groups": groups, "edges": edges, "theme": theme, "warnings": warnings}
