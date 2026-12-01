"""Select and update one page without reserializing its enclosing mxfile."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from hashlib import sha256
from xml.parsers import expat

from app.importer.xml_parser import (
    compress_diagram_content, guard_no_dtd, normalize_to_uncompressed, parse_drawio_bytes,
)
from app.schemas.api import ApiException, ErrorCode

PAGE_LIMIT = 32
XML_LIMIT = 10 * 1024 * 1024


@dataclass(frozen=True)
class SelectedPage:
    source: bytes
    start: int
    end: int
    xml: bytes
    compressed: bool
    max_bytes: int
    wrapper: bytes
    other_pages: tuple[bytes, ...]

    def replace(self, edited: bytes) -> bytes:
        def parse(data):
            return ET.fromstring(data, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True)))

        old_page = parse(self.wrapper + self.source[self.start:self.end] + b"</mxfile>").find("diagram")
        new_root = parse(edited)
        new_model = new_root.find("diagram/mxGraphModel") if new_root.tag == "mxfile" else new_root
        if new_model is None or new_model.tag != "mxGraphModel":
            raise ApiException(ErrorCode.DRAWIO_PARSE_FAILED, "edited page has no mxGraphModel")
        old_model = old_page.find("mxGraphModel")
        if self.compressed:
            old_page.text = compress_diagram_content(ET.tostring(new_model, encoding="unicode"))
        elif old_model is not None:
            position = list(old_page).index(old_model)
            new_model.tail = old_model.tail
            old_page.remove(old_model)
            old_page.insert(position, new_model)
        body = ET.tostring(old_page, encoding="utf-8")
        result = self.source[:self.start] + body + self.source[self.end:]
        guard_no_dtd(result, self.max_bytes)
        return result


def select_page(
    data: bytes, page_id: str, *, max_bytes: int = XML_LIMIT, validate_siblings: bool = False, max_cells: int = 5000,
) -> SelectedPage:
    """Return an uncompressed one-page view and the exact byte range to replace."""
    guard_no_dtd(data, max_bytes)
    parser = expat.ParserCreate("UTF-8")
    stack = []
    ids = set()
    start = end = None
    count = 0
    wrapper = b"<mxfile>"
    spans = []
    current_id = None
    current_start = 0

    def on_start(name, attrs):
        nonlocal count, current_id, current_start, wrapper
        if not stack and name == "mxfile":
            wrapper = ET.tostring(ET.Element("mxfile", attrs), encoding="utf-8",
                                  short_empty_elements=False).removesuffix(b"</mxfile>")
        if len(stack) == 1 and stack[0] == "mxfile" and name == "diagram":
            count += 1
            if count > PAGE_LIMIT:
                raise ApiException(ErrorCode.DRAWIO_UNSUPPORTED_CONTENT, f"mxfile exceeds the {PAGE_LIMIT}-page limit")
            current_id = attrs.get("id")
            if current_id and current_id in ids:
                raise ApiException(ErrorCode.DRAWIO_PARSE_FAILED, "mxfile contains duplicate page IDs")
            ids.add(current_id)
            current_start = parser.CurrentByteIndex
        stack.append(name)

    def on_end(name):
        nonlocal start, end
        if len(stack) == 2 and stack[0] == "mxfile" and name == "diagram":
            index = parser.CurrentByteIndex
            # Expat reports the closing tag start, or the position after a self-closing tag.
            tag_end = data.index(b">", index) + 1 if data[index:index + 9] == b"</diagram" else index
            if current_id == page_id:
                start, end = current_start, tag_end
            else:
                spans.append((current_start, tag_end))
        stack.pop()

    parser.StartElementHandler = on_start
    parser.EndElementHandler = on_end
    try:
        parser.Parse(data, True)
    except expat.ExpatError as exc:
        raise ApiException(ErrorCode.DRAWIO_PARSE_FAILED, "XML is not well-formed") from exc
    if start is None or end is None:
        raise ApiException(ErrorCode.DRAWIO_UNSUPPORTED_CONTENT, "specified pageId was not found in mxfile")
    view = wrapper + data[start:end] + b"</mxfile>"
    xml, compressed = normalize_to_uncompressed(view, max_bytes=max_bytes)
    if validate_siblings:
        total = len(xml)
        for lo, hi in spans:
            sibling, _ = normalize_to_uncompressed(wrapper + data[lo:hi] + b"</mxfile>", max_bytes=max_bytes)
            total += len(sibling)
            if total > max_bytes:
                raise ApiException(ErrorCode.DRAWIO_UPLOAD_TOO_LARGE, "combined uncompressed pages exceed the XML limit")
            parse_drawio_bytes(sibling, max_cells=max_cells, max_bytes=max_bytes)
    siblings = tuple(sha256(data[lo:hi]).digest() for lo, hi in spans)
    return SelectedPage(data, start, end, xml, compressed, max_bytes, wrapper, siblings)


def diagram_page_xml(data: bytes, page_id: str | None, *, max_bytes: int = XML_LIMIT) -> bytes:
    return select_page(data, page_id, max_bytes=max_bytes).xml if page_id is not None else data
