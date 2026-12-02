"""Read explicit clauses as evidence for a model draft.

Only a fully recognized set of clauses can replace a draft's topology.
Free-form clauses, conditions and unresolved pairings stay with human review.
"""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field
import re

from app.llm.topology_text import MAX_EDGES, MAX_NODES, device_quantity, name_key, safe_id
from app.schemas.graph import Appearance, GraphDocument, GraphEdge, GraphGroup, GraphNode, GraphWarning, LayoutSpec
from app.services.materials import alias_lookup, device_aliases

_SPLIT = re.compile(r"[。！？；，;!?,\n\r]|\.(?=\s|$)")
_JOIN = re.compile(r"\s*(?:、|和|与|以及|/|\band\b)\s*", re.I)
_VERB = re.compile(
    r"\s+(?:is\s+(?:directly\s+)?connected\s+to|connects?\s+to|calls?|"
    r"reads?\s+data\s+from(?:\s+the\s+database\s+named)?)\s+|"
    r"(?:将.{1,12}?|向)?写入|向|调用|访问|(?:分别|各自|均|都)?(?:物理连接|连接|直连|相连|(?<!直)接|连)(?!入)"
    r"|→|->", re.I,
)
_OPEN_ENDED = re.compile(r"任意|可能|或|尚未|待确认|至少|至多|等等|如果|按需|推测|\b(?:may|could|either|or|if)\b", re.I)
_NAME_QUALIFIERS = re.compile(r"^(?:绘制(?:冗余)?网络[：:]?\s*|已确认\s*|另有\s*|再\s*|仅(?:连接)?\s*|只\s*|"
                              r"(?:[一1]台|(?:an?|the)\s+)\s*)", re.I)
_RELATIVE = re.compile(r"(.+?)(?:位于|放在)(.+?)(?:的)?(上(?:面|方)|下(?:面|方)|左(?:边|侧)|右(?:边|侧))")
_ALIAS = re.compile(r"^[\w .·-]{1,80}$", re.UNICODE)
_FORBIDDEN_NAME = re.compile(r"连接|相连|调用|写入|传输|和|与|以及|不(?:连|接)|(?:台|组).*(?:连|接)(?!入)|"
                             r"\b(?:calls?|connect\w*|to|and|which|reads?)\b", re.I)
_STYLE = {
    "从左到右": ("direction", "RIGHT"), "从右到左": ("direction", "LEFT"),
    "从上到下": ("direction", "DOWN"), "从下到上": ("direction", "UP"),
    "draw left to right": ("direction", "RIGHT"), "draw right to left": ("direction", "LEFT"),
    "中心辐射布局": ("algorithm", "star"), "环形放射布局": ("algorithm", "star"),
    "横向扇出布局": ("algorithm", "star"),
    "不显示箭头": ("edgeArrowPolicy", "hidden"), "不显示箭头和标签": ("edgeArrowPolicy", "hidden"),
    "隐藏物理链路标签": ("edgeLabelPolicy", "hidden"), "隐藏连线标签": ("edgeLabelPolicy", "hidden"),
    "黑色细直线": ("edgeRouting", "straight"), "直线": ("edgeRouting", "straight"),
    "正交线": ("edgeRouting", "orthogonal"), "正交折线": ("edgeRouting", "orthogonal"),
    "cisco主题": ("themeId", "cisco"), "cisco经典网络主题": ("themeId", "cisco"),
    "use a cisco theme": ("themeId", "cisco"), "通信接入网络主题": ("themeId", "telecom"),
    "networks通用设备主题": ("themeId", "networks"), "现代网络主题": ("themeId", "modern"),
    "业务架构主题": ("themeId", "business"),
}


def _device(label: str):
    key = re.sub(r"[\s-]+", "_", re.sub(r"\s*\d+$", "", label).casefold())
    key = re.sub(r"^(vpn|fttr)_?", r"\1_", key)
    device = alias_lookup().get(key)
    if device:
        return device_aliases()[device]["kind"], device
    for pattern, kind in (
        (r"无线.*接入点$|.*配线架$|wireless access point", "generic"),
        (r".*(?:路由[器]?|router)(?:[ _]?[a-z])?$", "router"),
        (r".*(?:防火墙|firewall)(?:[ _]?[a-z])?$", "firewall"),
        (r".*(?:交换机|switch)(?:[ _]?[a-z])?$", "switch"),
        (r".*(?:数据库|\bdb)$", "database"),
        (r"公网|外网|互联网|internet|.*\bcloud$", "cloud"),
        (r".*(?:服务器|server)(?:[ _]?[a-z甲乙丙丁])?$", "server"),
        (r".*(?:终端|终端设备|客户端|client|terminal)[甲乙丙丁]?$", "client"),
        (r".*(?:服务|平台|系统|门户|网关|\bapi|\bportal|\bservice|\bgateway)$", "service"),
    ):
        if re.fullmatch(pattern, key.replace("_", " ")):
            return kind, None
    return None


def _endpoint(raw: str) -> tuple[str, str, str | None] | None:
    label = _NAME_QUALIFIERS.sub("", raw.strip(), count=1).strip()
    if match := re.fullmatch(r"(?:公网|外网|互联网)(「[^」]+」)", label):
        label = match[1]
    quoted = bool(re.fullmatch(r'「[^」]+」|“[^”]+”|"[^"]+"', label))
    if quoted:
        label = label[1:-1]
    elif (not _ALIAS.fullmatch(label) or _FORBIDDEN_NAME.search(label) or _OPEN_ENDED.search(label)
          or device_quantity(label)):
        return None
    device = _device(label)
    if device is None and (quoted or re.fullmatch(r"[A-Z][0-9]*", label)):
        device = ("generic", None)
    return (label, *device) if device else None


def _endpoints(raw: str, *, counted: bool = False):
    raw = re.sub(r"(?:分别|各自|均|都|之间物理|再|只)\s*$", "", raw.strip())
    parts = [raw] if _endpoint(raw) else _JOIN.split(raw)
    results = []
    for part in parts:
        quantity = device_quantity(part.removeprefix("每")) if counted else None
        if quantity:
            number, base = quantity
            item = _endpoint(base)
            if item is None or not 1 <= number <= MAX_NODES:
                return []
            label, kind, device = item
            results.extend((f"{label} {i:02d}" if number > 1 else label, kind, device) for i in range(1, number + 1))
        elif item := _endpoint(part):
            results.append(item)
        else:
            return []
    return results


@dataclass
class Facts:
    nodes: dict = field(default_factory=dict)
    groups: dict = field(default_factory=dict)
    members: dict = field(default_factory=dict)
    edges: list = field(default_factory=list)
    constraints: list = field(default_factory=list)
    options: dict = field(default_factory=dict)
    edge_style: dict = field(default_factory=dict)
    last_targets: list = field(default_factory=list)
    pending: bool = False
    negative_pairs: set = field(default_factory=set)
    quantities: dict = field(default_factory=dict)
    aggregate: dict = field(default_factory=dict)
    icons: dict = field(default_factory=dict)

    def names(self, items) -> list[str]:
        self.nodes.update((name_key(item[0]), item) for item in items)
        return [name_key(item[0]) for item in items]

    def clause(self, clause: str, diagram_type: str) -> bool:
        style = re.sub(r"^(?:采用|使用|图纸|连线采用|线型为)\s*", "", clause, flags=re.I).casefold()
        if style in _STYLE:
            key, value = _STYLE[style]
            if key in self.options and self.options[key] != value:
                return False
            self.options[key] = value
            if style == "不显示箭头和标签":
                self.options["edgeLabelPolicy"] = "hidden"
            elif style == "黑色细直线":
                self.edge_style.update(strokeColor="#000000", strokeWidth=1)
            if style == "横向扇出布局":
                self.options["templateId"] = "fanout"
            return True
        if re.fullmatch(r"其余关系未指定|厂商未知|the link is physical|禁止补写地址和端口|设备名称按引号原样保留|绘制(?:冗余)?网络",
                        clause, re.I):
            return True
        if self.edges and (match := re.fullmatch(r"(?:链路名称(?:叫|为)|带宽(?:为|是)?)\s*[：:]?\s*(.{1,100})", clause)):
            self.edges[-1]["bandwidth" if clause.startswith("带宽") else "label"] = match[1]
            return True
        if match := re.fullmatch(r"(?:节点)?(.+?)(?:使用|采用)\s*(.{1,120}?)\s*图标", clause):
            item = _endpoint(match[1])
            if item:
                ident, = self.names([item])
                self.icons[ident] = match[2].strip()
                return True
        if re.fullmatch(r"未提供任何连接关系|没有任何连接关系", clause):
            return not self.edges
        if re.fullmatch(r"(?:目前)?没有(?:调用或数据|调用|数据|连接)关系", clause):
            return not self.edges
        if re.fullmatch(r".*尚未确定(?:配对|端点|链路)(?:和链路)?|(?:列出|保留)已知设备并将.+标成待确认", clause):
            self.pending = True
            return True
        if _OPEN_ENDED.search(clause):
            return False
        if match := _RELATIVE.fullmatch(clause):
            left, right = _endpoint(match[1]), _endpoint(match[2])
            if left and right:
                a, b = self.names([left, right])
                self.constraints.append({"type": "relativePosition", "source": a, "target": b,
                                         "position": {"上": "above", "下": "below", "左": "left", "右": "right"}[match[3][0]]})
                return True
        if match := re.fullmatch(r"(.+?)(?:里|内)?包含(.+)", clause):
            items = _endpoints(match[2])
            if items and re.fullmatch(r"[\w -]{1,50}(?:区|组|机房|网络|Zone|Region)", match[1], re.I):
                return self.add_group(match[1], self.names(items))
        if match := re.fullmatch(r"(.+?)(?:为|是)(?:两个|两台|两个相互)?独立模块", clause):
            items = _endpoints(match[1])
            if items:
                self.names(items)
                return True
        if match := re.fullmatch(r"(.+?)之间(?:没有连线|不连接)", clause):
            items = _endpoints(match[1])
            if len(items) == 2:
                self.negative_pairs.add(frozenset(self.names(items)))
                return True
        if (match := re.fullmatch(r"(.+?)依次(?:物理)?连接", clause)) and len(items := _endpoints(match[1])) >= 2:
            identifiers = self.names(items)
            self.edges.extend({"source": a, "target": b, "kind": "physical", "direction": "undirected"}
                              for a, b in zip(identifiers, identifiers[1:]))
            self.last_targets = identifiers[-1:]
            return len(self.edges) <= MAX_EDGES
        if self.last_targets and (match := re.fullmatch(
            r"(?:([一二两三四五六七八九十\d]+)[台个](.+?))?(?:放在最下方|在同一排|同排(?:从左到右按编号排序)?)", clause
        )):
            ids = self.last_targets
            if match[1]:
                quantity = device_quantity(match[1] + "台" + match[2])
                if not quantity or quantity[0] != len(ids):
                    return False
            if len(ids) < 2:
                return False
            self.constraints.append({"type": "align", "axis": "y", "mode": "center", "nodes": ids})
            if clause.endswith("按编号排序"):
                values = [re.search(r"\d+$", self.nodes[ident][0]) for ident in ids]
                if not all(values) or len({int(value[0]) for value in values}) != len(values):
                    return False
                order = [ident for _, ident in sorted(zip((int(value[0]) for value in values), ids))]
                self.constraints.append({"type": "order", "axis": "x", "nodes": order})
            if clause.endswith("放在最下方"):
                self.constraints.extend({"type": "relativePosition", "position": "above", "source": a, "target": b}
                                        for a in self.nodes if a not in ids for b in ids)
            return True
        if match := re.fullmatch(r"(.+?)[一二两三四五六七八九十\d]+台设备", clause):
            if items := _endpoints(match[1]):
                count = re.search(r"([一二两三四五六七八九十\d]+)台设备$", clause)
                if device_quantity(count[0])[0] == len(items):
                    self.names(items)
                    return True
        if match := re.fullmatch(r"(.+组)[（(]([一二两三四五六七八九十\d]+)\s*台[)）](?:聚合显示)?", clause):
            item = _endpoint(match[1].removesuffix("组"))
            quantity = device_quantity(match[2] + "台设备")
            if item and quantity:
                key, = self.names([(match[1], *item[1:])])
                self.aggregate[key] = quantity[0]
                return True
        if self.nodes and re.fullmatch(r".{1,50}通过(?:某台|未指定的).{1,40}(?:处理|转发).{1,20}", clause):
            self.pending = True
            return True
        if (match := re.fullmatch(r"(.{1,24})都(?:是|为)(.{1,25})", clause)) and self.last_targets:
            quantity, device = device_quantity(match[1]), _endpoint(match[2])
            return bool(quantity and quantity[0] == len(self.last_targets) and device and
                        all(self.nodes[ident][1] == device[1] for ident in self.last_targets))
        if not _VERB.search(clause) and (quantity := device_quantity(clause)) and (items := _endpoints(clause, counted=True)):
            self.quantities[name_key(quantity[1])] = items
            self.names(items)
            return True
        if (clause.startswith("另有") or re.fullmatch(r'「[^」]+」', clause)) and (
            items := _endpoints(_NAME_QUALIFIERS.sub("", clause, count=1))
        ):
            self.names(items)
            return True
        return self.relation(clause, diagram_type)

    def add_group(self, label: str, ids: list[str]) -> bool:
        key = name_key(label)
        if any(ident in self.members and self.members[ident] != key for ident in ids):
            return False
        self.groups[key] = label
        self.members.update(dict.fromkeys(ids, key))
        return True

    def relation(self, clause: str, diagram_type: str) -> bool:
        # Recurrences refer to the last asserted target, never an arbitrary group member.
        clause = re.sub(r"^(?:and\s+)?", "", clause, flags=re.I)
        if clause.casefold().startswith("which ") and len(self.last_targets) == 1:
            clause = self.nodes[self.last_targets[0]][0] + clause[5:]
        multiplicity = 2 if re.search(r"(?:通过)?双链路(?:连接|直连)|(?:之间)?为物理双链路", clause) else 1
        clause = re.sub(r"(?:通过)?双链路(?=连接|直连)|(?:之间)?为物理双链路", lambda m: "物理连接" if "为" in m[0] else "", clause)
        if match := re.fullmatch(r"(?:仅连接)?(.+?)之间(?:物理)?直连", clause):
            clause = match[1] + "物理连接"
        elif clause.startswith("仅连接") and (items := _endpoints(clause[3:])) and len(items) == 2:
            clause = items[0][0] + "物理连接" + items[1][0]
        candidates = []
        for verb in _VERB.finditer(clause):
            source, target = clause[:verb.start()], clause[verb.end():]
            each = bool(re.match(r"(?:每|各)台", source) or re.search(r"各自|均连接|都连接", verb[0]))
            reference = re.fullmatch(r"(?:每|各)台(.+?)(?:分别|各自)?", source)
            source = source.removeprefix("每")
            group = re.match(r"^(.{1,30}?(?:区|机房))内的(.+)$", target.strip())
            if group:
                target = group[2]
            if verb[0] == "向":
                target = re.sub(r"(?:写入数据|传输数据|发送数据|读写数据)$", "", target)
                if target == clause[verb.end():]:
                    continue
            quantity = device_quantity(source) if each else None
            cohort = [item for key, item in self.nodes.items()
                      if quantity and re.fullmatch(re.escape(name_key(quantity[1])) + r"(?:[a-z甲乙丙丁]|\d+)", key)]
            if reference:
                left = self.quantities.get(name_key(reference[1]), [])
            elif quantity and len(cohort) == quantity[0]:
                left = cohort
            elif quantity or device_quantity(target):
                # The existing quantity review handles standalone one-to-many declarations.
                continue
            else:
                left = _endpoints(source)
            right = _endpoints(target)
            if left and not right and not target.strip() and len(left) == 2:
                left, right = left[:1], left[1:]
            if not left or not right or set(left) & set(right):
                continue
            word = verb[0].strip().casefold()
            kind = ("dataflow" if re.search(r"写入|^向$|reads? data", word)
                    else "logical" if re.search(r"调用|访问|calls?", word) or diagram_type == "business_architecture"
                    else "physical")
            candidates.append((left, right, kind, bool(reference), group[1] if group else None))
        if len(candidates) != 1:
            return False
        left, right, kind, each, group = candidates[0]
        lhs, rhs = self.names(left), self.names(right)
        if group and not self.add_group(group, rhs):
            return False
        if min(len(lhs), len(rhs)) > 1 and not each:
            self.pending = True
            return True
        if len(lhs) * len(rhs) * multiplicity + len(self.edges) > MAX_EDGES:
            return False
        for a in lhs:
            for b in rhs:
                edge = {"source": a, "target": b, "kind": kind,
                        "direction": "undirected" if kind == "physical" else "forward"}
                self.edges.extend(edge | {"pathIndex": index} for index in range(multiplicity))
        self.last_targets = list(dict.fromkeys([*self.last_targets, *rhs])) if len(rhs) == 1 and self.edges and (
            len(self.edges) > 1 and self.edges[-2]["source"] == lhs[0]) else rhs
        return True


def reconcile_explicit_source(text: str, doc: GraphDocument) -> bool:
    """Repair only from closed, unambiguous assertions and keep exact IDs where possible."""
    facts = Facts()
    clauses = [part.strip() for part in _SPLIT.split(text) if part.strip()]
    if (not all(facts.clause(clause, doc.diagramType) for clause in clauses) or not 0 < len(facts.nodes) <= MAX_NODES
            or len(facts.groups) > 200 or len(facts.constraints) > 100):
        return False
    if any(frozenset((edge["source"], edge["target"])) in facts.negative_pairs for edge in facts.edges):
        return False
    # Rephrasing the same connection is not a second cable. A declared
    # parallel pair retains both paths even with identical endpoint names.
    seen = set()
    distinct = []
    for edge in facts.edges:
        endpoints = (frozenset((edge["source"], edge["target"])) if edge["kind"] == "physical"
                     else (edge["source"], edge["target"]))
        key = (endpoints, edge["kind"], edge.get("label"), edge.get("bandwidth"), edge.get("pathIndex", 0))
        if key not in seen:
            distinct.append({field: value for field, value in edge.items() if field != "pathIndex"})
        seen.add(key)
    facts.edges = distinct
    old_nodes = defaultdict(list)
    for node in doc.nodes:
        old_nodes[name_key(node.label)].append(node)
    used = {obj.id for obj in [*doc.nodes, *doc.edges, *doc.groups]}
    old_groups = {name_key(group.label): group for group in doc.groups}
    groups = {key: GraphGroup(id=old_groups[key].id if key in old_groups else safe_id(f"group_{i}", used), label=label)
              for i, (key, label) in enumerate(facts.groups.items(), 1)}
    nodes = {}
    for i, (key, (label, kind, device)) in enumerate(facts.nodes.items(), 1):
        previous = next((candidate for candidate in old_nodes[key] if candidate.kind == kind),
                        old_nodes[key][0] if old_nodes[key] else None)
        props = {k: value for k, value in (previous.properties if previous else {}).items()
                 if k not in {"deviceType", "deviceTypeRaw", "networkRole", "tier"}}
        if device:
            props["deviceType"] = device
        if key in facts.aggregate:
            props.update(quantity=facts.aggregate[key], displayMode="aggregate")
        group = groups.get(facts.members.get(key))
        styles = (previous.style if previous else {}) | ({"iconHint": facts.icons[key]} if key in facts.icons else {})
        nodes[key] = GraphNode(id=previous.id if previous else safe_id(f"{device or kind}_{i}", used),
                               label=label, kind=kind, properties=props, groupId=group.id if group else None,
                               style=styles, origin="ai")

    def relation(source, target, kind):
        if kind == "physical":
            source, target = sorted((source, target))
        return source, target, kind

    old_edges = defaultdict(deque)
    for edge in doc.edges:
        old_edges[relation(edge.source, edge.target, edge.kind)].append(edge)
    edges = []
    for i, assertion in enumerate(facts.edges, 1):
        data = assertion | {"source": nodes[assertion["source"]].id, "target": nodes[assertion["target"]].id}
        prior = old_edges[relation(data["source"], data["target"], data["kind"])]
        previous = prior.popleft() if prior else None
        if previous:
            for end in ("source", "target"):
                field_name = end + "Port"
                port_side = end if getattr(previous, end) == data[end] else ("target" if end == "source" else "source")
                port = getattr(previous, port_side + "Port")
                if port and port.casefold() in text.casefold():
                    data[field_name] = port
        edges.append(GraphEdge(id=previous.id if previous else safe_id(f"link_{i}", used), **data, style=facts.edge_style))
    constraints = [
        rule | ({"nodes": [nodes[ident].id for ident in rule["nodes"]]} if "nodes" in rule else
                {end: nodes[rule[end]].id for end in ("source", "target")}) for rule in facts.constraints
    ]
    options = facts.options.copy()
    layout = {key: options.pop(key) for key in ("algorithm", "direction", "templateId") if key in options}
    doc.layout = LayoutSpec.model_validate({"algorithm": "layered", "direction": "DOWN", "preserveManualPositions": True,
                                            **layout, "constraints": constraints})
    doc.appearance = Appearance.model_validate(options) if options else None
    doc.nodes, doc.edges, doc.groups = list(nodes.values()), edges, list(groups.values())
    doc.warnings = [warning for warning in doc.warnings if warning.code == "LLM_DRAFT_RECOVERED"]
    if facts.pending:
        doc.warnings.append(GraphWarning(code="AMBIGUOUS_RELATION", message="连线两端均有多个设备，请明确配对。",
                                         requiresConfirmation=True))
    return True
