"""Translate the pinned drawio-mcp contracts into native file operations."""
from __future__ import annotations

import json
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass
from html import unescape
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.sax.saxutils import quoteattr

from app.importer.pages import SelectedPage, select_page
from app.importer.xml_parser import decompress_diagram_content, guard_no_dtd, parse_drawio_bytes
from app.schemas.api import ApiException, ErrorCode
from app.services.mcp import DrawioMcp, failed, text_blocks


@dataclass
class PageView:
    model: bytes
    selected: SelectedPage | None


def native_file(model: bytes, name: str, page_id: str = "page-1") -> bytes:
    header = f'<?xml version="1.0" encoding="UTF-8"?>\n<mxfile compressed="false"><diagram id={quoteattr(page_id)} name={quoteattr(name)}>'
    return header.encode() + model + b"</diagram></mxfile>\n"


def model_xml(data: bytes, limit: int) -> bytes:
    guard_no_dtd(data, limit)
    try:
        tree = ET.fromstring(data, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True)))
    except ET.ParseError as exc:
        raise ApiException(ErrorCode.DRAWIO_PARSE_FAILED, "draw.io XML 无法解析") from exc
    model = tree if tree.tag == "mxGraphModel" else tree.find("diagram/mxGraphModel")
    if model is None or model.find("root") is None:
        raise ApiException(ErrorCode.DRAWIO_PARSE_FAILED, "draw.io 文件缺少 mxGraphModel/root")
    model.tail = None
    return ET.tostring(model, encoding="utf-8")


def editor_fragment(text: str, tool: str) -> str:
    for line in text.splitlines():
        if line.startswith("https://app.diagrams.net/"):
            url = urlsplit(line)
            if url.scheme == "https" and url.netloc == "app.diagrams.net" and url.path == "/" and url.fragment:
                return url.fragment
    raise failed(tool, "官方工具未返回可解析的 draw.io 编辑器数据")


def xml_from_link(text: str, limit: int) -> bytes:
    tool = "open_drawio_xml"
    if "ELK layout pass could not run" in text:
        raise failed(tool, "官方 ELK 布局执行失败")
    fragment = editor_fragment(text, tool)
    if not fragment.startswith("R"):
        raise failed(tool, "官方工具返回的编辑器数据不含 XML")
    try:
        # The compressed stream contains URI-encoded text, which can be up to
        # three times the size of its UTF-8 XML. Apply the XML limit again after decoding.
        xml = decompress_diagram_content(fragment[1:], max_decompressed_bytes=limit * 3).encode()
        guard_no_dtd(xml, limit)
        return xml
    except ApiException as exc:
        raise failed(tool, "官方工具返回了无效或过大的 XML") from exc


class DrawioTools:
    def __init__(self, mcp: DrawioMcp, max_cells: int) -> None:
        self.mcp = mcp
        self.limit = mcp.xml_limit
        self.max_cells = max_cells
        self._references: dict[str, str] = {}

    async def _text(self, server: str, tool: str, args: dict) -> list[str]:
        return text_blocks(await self.mcp.call(server, tool, args), tool)

    def parse(self, data: bytes, *, floating_edges=False):
        return parse_drawio_bytes(data, max_cells=self.max_cells, max_bytes=self.limit,
                                  require_edge_terminals=not floating_edges)

    def _check_semantic_output(self, source: dict, model: bytes) -> None:
        if source.get("type") not in {"flowchart", "swimlane"}:
            return
        cells = self.parse(model, floating_edges=True).cell_by_id
        for entity in [*source.get("groups", []), *source.get("nodes", [])]:
            ident = entity["id"]
            cell = cells.get(ident)
            parent = entity.get("group")
            if not cell or not cell.vertex or (parent and cell.parent != parent):
                raise ApiException(ErrorCode.TOPOLOGY_MISMATCH, "官方转换遗漏节点、泳道或分组关系", [ident])
        members = {entity["id"] for section in ("nodes", "groups") for entity in source.get(section, [])}
        expected = Counter((edge["from"], edge["to"], edge.get("label", "")) for edge in source.get("edges", []))
        actual = Counter((cell.source, cell.target, unescape(cell.value or "")) for cell in cells.values()
                         if cell.edge and cell.source in members and cell.target in members)
        if actual != expected:
            raise ApiException(ErrorCode.TOPOLOGY_MISMATCH, "官方转换的连接数量、端点或分支标签与原文不一致")

    async def reference(self, format_: str) -> str:
        self.mcp.require_ready()
        if format_ not in self._references:
            self._references[format_] = (await self._text("tool", "get_drawio_reference", {"format": format_}))[0]
        return self._references[format_]

    async def xml(self, data: bytes, *, floating_edges=False, **options) -> bytes:
        self.parse(data, floating_edges=floating_edges)
        if options.get("postLayout") and options.get("routing"):
            raise ValueError("ELK and libavoid require separate official calls")
        result = await self.mcp.call("tool", "open_drawio_xml", {"content": data.decode(), **options})
        if isinstance(result.structuredContent, dict) and isinstance(result.structuredContent.get("xml"), str):
            output = result.structuredContent["xml"].encode()
        else:
            output = xml_from_link(text_blocks(result, "open_drawio_xml")[0], self.limit)
        try:
            self.parse(output, floating_edges=floating_edges)
        except ApiException as exc:
            raise failed("open_drawio_xml", "官方 XML 输出未通过图纸校验") from exc
        return output

    async def convert(self, format_: str, source: str | dict, name: str, layout: bool) -> tuple[bytes, bool]:
        tool = "create_semantic_diagram" if format_ == "semantic" else "create_diagram"
        if len(json.dumps(source, ensure_ascii=False).encode()) > self.limit:
            raise ApiException(ErrorCode.DRAWIO_UPLOAD_TOO_LARGE, "绘图输入超过大小限制")
        if format_ == "xml":
            xml = await self.xml(str(source).encode(), floating_edges=True, **({"postLayout": "elk"} if layout else {}))
            model = model_xml(xml, self.limit)
            return self._native(model, name), False
        if format_ in {"mermaid", "csv"}:
            open_tool = "open_drawio_" + format_
            args = {"content": source}
            if layout and format_ == "mermaid":
                args["postLayout"] = "elk"
            text = (await self._text("tool", open_tool, args))[0]
            fragment = editor_fragment(text, open_tool)
            try:
                prefix, encoded = fragment.split("=", 1)
                payload = json.loads(unquote(encoded))
                if prefix != "create" or payload["type"] != format_ or payload["compressed"] is not True:
                    raise ValueError("unexpected editor fragment")
                source = decompress_diagram_content(payload["data"], max_decompressed_bytes=self.limit * 3)
                if len(source.encode()) > self.limit:
                    raise ValueError("decoded source exceeds limit")
            except (ApiException, KeyError, TypeError, ValueError) as exc:
                raise failed(open_tool, "官方编辑器链接未包含可转换的源数据") from exc
        args = source if format_ == "semantic" else {format_: source}
        result = await self.mcp.call("app", tool, args)
        response = [item.text for item in result.content if getattr(item, "type", None) == "text"]
        try:
            payload = result.structuredContent if result.structuredContent and "xml" in result.structuredContent else json.loads(response[0])
        except (ValueError, IndexError) as exc:
            raise failed(tool, "官方转换结果格式无效") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("xml"), str):
            raise ApiException(ErrorCode.DRAWIO_UNSUPPORTED_CONTENT, "该源格式或图类需要官方 Viewer 才能生成 XML", {"tool": tool})
        model = model_xml(payload["xml"].encode(), self.limit)
        if format_ == "semantic" and isinstance(source, dict):
            self._check_semantic_output(source, model)
        if format_ == "mermaid" and payload.get("postLayout") == "elk":
            direction = "horizontal" if payload.get("direction") == "horizontal" else "vertical"
            model = model_xml(await self.xml(model, floating_edges=True, postLayout="elk", direction=direction), self.limit)
        return self._native(model, name), any(text.startswith("WARNINGS") for text in response[1:])

    def _native(self, model: bytes, name: str) -> bytes:
        data = native_file(model, name)
        parse_drawio_bytes(data, max_cells=self.max_cells, max_bytes=self.limit, require_edge_terminals=False)
        return data

    async def read_page(self, data: bytes, page_id: str | None, *, require_choice=False) -> PageView:
        guard_no_dtd(data, self.limit)
        try:
            tree = ET.fromstring(data)
        except ET.ParseError as exc:
            raise ApiException(ErrorCode.DRAWIO_PARSE_FAILED, "draw.io XML 无法解析") from exc
        bare = tree.tag == "mxGraphModel"
        if bare:
            if page_id:
                raise ApiException(ErrorCode.DRAWIO_UNSUPPORTED_CONTENT, "图纸没有指定的 pageId")
            tree = ET.fromstring(native_file(ET.tostring(tree, encoding="utf-8"), "Page"))
        pages = tree.findall("diagram") if tree.tag == "mxfile" else []
        if not 1 <= len(pages) <= 32:
            raise ApiException(ErrorCode.DRAWIO_UNSUPPORTED_CONTENT, "图纸需要包含 1 至 32 页")
        ids = [page.get("id") for page in pages]
        if len(pages) > 1 and (None in ids or len(ids) != len(set(ids))):
            raise ApiException(ErrorCode.DRAWIO_UNSUPPORTED_CONTENT, "多页图纸需要不同的 pageId")
        if page_id is not None and page_id not in ids:
            raise ApiException(ErrorCode.DRAWIO_UNSUPPORTED_CONTENT, "图纸没有指定的 pageId")
        index = ids.index(page_id) if page_id is not None else 0
        selected = select_page(data, ids[index], max_bytes=self.limit, max_cells=self.max_cells,
                               validate_siblings=True) if not bare and (page_id is not None or len(pages) == 1) else None
        if selected:
            self.parse(selected.xml)
        elif len(pages) == 1:
            self.parse(data)
        elif not require_choice:
            raise ApiException(ErrorCode.DRAWIO_UNSUPPORTED_CONTENT, "请指定要处理的 pageId")
        # Canonicalize only the scratch copy for the official page tool's XML
        # scanner. The source stays authoritative for untouched pages and XML.
        with tempfile.TemporaryDirectory(dir=self.mcp.work) as work:
            path = Path(work) / "input.drawio"
            path.write_bytes(ET.tostring(tree, encoding="utf-8"))
            meta = json.loads((await self._text("tool", "list_pages", {"path": str(path)}))[0])
            if len(meta) != len(pages) or any(row.get("index") != i or (unescape(row.get("id") or "") or None) != ids[i]
                                               for i, row in enumerate(meta)):
                raise failed("list_pages", "官方页信息与上传文件不一致")
            if len(pages) > 1 and page_id is None:
                available = [{"pageId": ids[i], "name": page.get("name") or ids[i]} for i, page in enumerate(pages)]
                raise ApiException(ErrorCode.DRAWIO_UNSUPPORTED_CONTENT, "请选择要导入的 pageId", {"pages": available})
            body = (await self._text("tool", "get_page", {"path": str(path), "page": str(index)}))[0].encode()
        self.parse(body)
        original = selected.xml if selected else data
        if ET.tostring(ET.fromstring(body)) != ET.tostring(ET.fromstring(model_xml(original, self.limit))):
            raise failed("get_page", "官方页内容与上传文件不一致")
        return PageView(body, selected)

    async def write_page(self, source: bytes, view: PageView, changed: bytes) -> bytes:
        model = model_xml(changed, self.limit)
        self.parse(model)
        selected = view.selected
        with tempfile.TemporaryDirectory(dir=self.mcp.work) as work:
            path = Path(work) / "target.drawio"
            # Only the target page is writable by the subprocess. Keep the
            # original page wrapper, encoding and siblings outside the staging file.
            if selected is None:
                scratch = ET.fromstring(native_file(model_xml(source, self.limit), "Page"))
            else:
                before = selected.wrapper + selected.source[selected.start:selected.end] + b"</mxfile>"
                scratch = ET.fromstring(before)
            path.write_bytes(ET.tostring(scratch, encoding="utf-8"))
            await self._text("tool", "set_page", {"path": str(path), "page": "0", "content": model.decode()})
            updated = path.read_bytes()
            guard_no_dtd(updated, self.limit)
        body = ET.fromstring(updated).find("diagram")
        if body is None:
            raise failed("set_page", "官方文件更新未保留目标页")
        compressed = selected is not None and selected.compressed
        payload = (body.text or "").strip().encode() if compressed else model_xml(updated, self.limit)
        check = decompress_diagram_content(payload.decode()).encode() if compressed else payload
        if model_xml(check, self.limit) != model:
            raise failed("set_page", "官方写入内容与预览不一致")
        return selected.replace_body(payload) if selected is not None else payload
