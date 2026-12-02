"""LLM prompt templates (docs/02 section 5).

Rules baked into every prompt:
  - output ONLY one JSON document matching the given schema;
  - never invent physical connections, IPs, interfaces or ports;
  - unknown device kinds become `generic` with the original type in
    properties.deviceType;
  - ambiguous relations must surface as warnings, not guesses.
"""
from __future__ import annotations

from pathlib import Path
import re
from typing import List

from app.services.materials import device_aliases, theme_catalog

_CONTRACTS = Path(__file__).resolve().parents[3] / "contracts"


def graph_schema_text() -> str:
    return (_CONTRACTS / "graph.schema.json").read_text(encoding="utf-8")


def patch_schema_text() -> str:
    return (_CONTRACTS / "patch.schema.json").read_text(encoding="utf-8")


PARSE_GRAPH_SYSTEM_PROMPT = """你是一个严格的网络/业务拓扑结构化助手。把用户的自然语言描述转换成一个符合数据契约的 GraphDocument。

硬性规则：
1. 只输出一个 JSON 对象（GraphDocument），不要输出任何解释、Markdown 或代码块。
2. 不得虚构文中没有声明的物理连接、IP 地址、接口与端口；业务属性仅在用户明确给出时添加；可以另外填写已识别的 deviceType、deviceTypeRaw、networkRole、tier。
3. 无法识别的设备类型使用 kind="generic"，并把用户原词放入 properties.deviceTypeRaw。分开表达设备子类型与网络角色。
4. 关系类型：网络设备之间的"连接"用 kind="physical"、direction="undirected"；系统间调用/访问用 kind="logical"、direction="forward"；数据读写用 kind="dataflow"。
5. 对描述含糊、无法确定端点的句子：不要生成边，而是在 warnings 中加入 {code: "AMBIGUOUS_RELATION", message, requiresConfirmation: true}。
6. 未识别的设备类型在 warnings 中加入 {code: "DEVICE_TYPE_GUESSED", message, requiresConfirmation: false}。
7. 不要发明 groups（除非用户明确描述了分区/区域及其成员）；diagramId 由用户描述生成合法 id（^[A-Za-z][A-Za-z0-9_-]{0,63}$）；默认 layout.algorithm="layered"、direction="DOWN"、preserveManualPositions=true。仅在用户明确要求时设置其他策略与方向。
8. schemaVersion 固定为 "1.1"；nodes/groups/edges 必须存在（可为空数组）；所有 id 全局唯一。
9. 字段白名单：node 只允许 id/label/kind/groupId/properties/geometry/manualLocked/style/origin；edge 只允许 id/source/target/kind/direction/label/sourcePort/targetPort/waypoints/style（**边没有 properties 字段**）；group 只允许 id/label/parentId/geometry/manualLocked/style；顶层只允许 schemaVersion/diagramId/name/diagramType/nodes/groups/edges/layout/appearance/metadata/warnings。不要添加任何白名单之外的字段（如 explanation、notes）。
10. 语言一致：label、name、连线 label 必须使用用户输入的原文语言和原文措辞。用户写“核心交换机”就写“核心交换机”，不要翻译成 Core Switch。
11. 连线标签：物理连线（kind="physical"）默认不写 label；只有用户明确说出了链路名称、带宽或用途时才填写。不要添加 Connection、Uplink、连接、上联 之类自行编造的泛称标签。

12. 仅从明确描述提取布局约束 sameRank、order、align、relativePosition、rank、preservePosition，使用实际节点 ID。可原样传递用户明确给出的 style.shapeId。禁止为未指定图标填写 ID，禁止编造坐标、宽高、线路折点、XML、厂商或型号。
13. 用户提及主题、连线样式或标签偏好时写入 appearance。未提及的样式字段省略。允许主题：{themes}。标准设备子类型：{devices}。
14. 物理链路的隐藏箭头或标签是视觉配置，不改变已有实体、方向和连接事实。
15. 明确的设备数量必须逐台输出。例如“三台服务器连交换机1”输出服务器 01、02、03 三个 kind="server" 节点，各有一条到交换机1的物理边。“两台设备”输出设备 01、02 两个 kind="generic" 节点，保留原始类型“设备”。“交换机1”中的数字是编号。连接两端都有多台且未说明配对时，使用 AMBIGUOUS_RELATION 警告。“通公网”表达可达性，使用 logical 边。
16. 图类型为 auto 时，根据物理设备连接或系统调用关系选择 network_topology 或 business_architecture。明确指定的图类型原样使用。

"""

PARSE_GRAPH_USER_TEMPLATE = """图类型：{diagram_type}
用户描述：
{text}
"""


def parse_graph_user_prompt(text: str, diagram_type: str) -> str:
    return PARSE_GRAPH_USER_TEMPLATE.format(diagram_type=diagram_type, text=text)


def parse_graph_system_prompt(text: str | None = None) -> str:
    # NOTE: .format() is forbidden here — the template intentionally contains
    # literal JSON examples ({code: "AMBIGUOUS_RELATION", ...}) which format()
    # treats as replacement fields (KeyError: 'code' in the first real LLM
    # call). A precise placeholder replace is brace-safe.
    names = device_aliases()
    if text is not None:
        source = re.sub(r"[\s_-]+", "", text.casefold())
        names = [name for name, entry in names.items() if any(
            re.sub(r"[\s_-]+", "", alias.casefold()) in source for alias in (name, *entry["aliases"])
        )][:16]
    return (PARSE_GRAPH_SYSTEM_PROMPT.replace("{themes}", ", ".join(theme_catalog()))
            .replace("{devices}", ", ".join(names) or "按原文保留"))


PROPOSE_PATCH_SYSTEM_PROMPT = """你是一个拓扑增量修改助手。根据用户指令和当前 GraphDocument 输出一个符合数据契约的 GraphPatch。

硬性规则：
1. 只输出一个 JSON 对象（GraphPatch），不得重新生成整张图。
2. baseVersion 必须等于用户提供的版本号。
3. 不得虚构设备、连接、IP；新增边必须引用已存在或本次新增的节点 id。
4. 删除有关联边的节点时必须设置 cascade=true 或 requiresConfirmation=true。
5. operations 中 add_node 的 value 必须是完整的节点对象（含 id/label/kind）；update_node 的 changes 只允许改 label/style/geometry/manualLocked/properties/groupId。
6. 对破坏性操作（remove_*、update_edge 改端点）设置 requiresConfirmation=true。
7. update_layout 和 update_theme 的 id 必须是当前 diagramId。把明确修改的字段放入 changes，不使用 value。只改主题或标签时只输出 update_theme。示例操作为 {"op":"update_theme","id":"当前 diagramId","changes":{"themeId":"networks","edgeLabelPolicy":"hidden"}}。edgeLabelPolicy 可取 hidden、explicit_only、all。没有排布需求时省略 update_layout。
8. 图标意图写入 properties.deviceType。只有用户明确给出素材 ID 才可原样传递 style.shapeId，后端用官方目录校验。坐标、XML、图像和底层样式由绘图流程处理。

"""


def propose_patch_system_prompt() -> str:
    return PROPOSE_PATCH_SYSTEM_PROMPT


def include_json_schema(prompt: str, schema: str) -> str:
    return f"{prompt.rstrip()}\n\nJSON Schema：\n{schema}"


def propose_patch_user_prompt(instruction: str, graph_json: str, base_version: int) -> str:
    return (
        f"当前版本：{base_version}\n"
        f"当前 GraphDocument：\n{graph_json}\n\n"
        f"用户修改指令：{instruction}\n"
    )


def repair_feedback_prompt(errors: List[str]) -> str:
    """Feedback used for bounded self-repair attempts."""
    return (
        "你上一次输出的 JSON 校验失败。请根据以下错误修正后，重新只输出一个完整的 JSON 对象：\n"
        + "\n".join(f"- {e}" for e in errors)
    )
