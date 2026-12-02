"""Native file delivery for source formats understood by the official servers."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from app.api.envelope import ok
from app.schemas.api import ApiException, ErrorCode

router = APIRouter(prefix="/api/v1/drawio")


class NativeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: Literal["xml", "mermaid", "csv", "plantuml", "semantic"]
    name: str = Field(default="Diagram", min_length=1, max_length=120)
    source: str | dict
    layout: bool = False


@router.get("/reference/{format_}")
async def reference(request: Request, format_: Literal["xml", "mermaid"]):
    return ok(request, {"reference": await request.app.state.drawing.reference(format_)})


@router.post("/convert")
async def convert(request: Request, body: NativeRequest):
    if (body.format == "semantic") != isinstance(body.source, dict) or not body.source:
        raise ApiException(ErrorCode.SCHEMA_INVALID, "请选择与源内容匹配的格式")
    if body.format == "semantic" and body.source.get("type") not in {"flowchart", "swimlane"}:
        raise ApiException(ErrorCode.DRAWIO_UNSUPPORTED_CONTENT, "当前官方语义工具提供流程图和泳道图")
    if isinstance(body.source, dict):
        limit = request.app.state.settings.max_xml_cells
        count = sum(len(body.source[key]) for key in ("nodes", "edges", "groups")
                    if isinstance(body.source.get(key), list))
        if count > limit:
            raise ApiException(ErrorCode.DRAWIO_UPLOAD_TOO_LARGE, "语义图纸超过对象数量限制")
    data, warnings = await request.app.state.drawing.convert(body.format, body.source, body.name, body.layout)
    return Response(data, media_type="application/xml", headers={
        "Content-Disposition": 'attachment; filename="diagram.drawio"', "X-Content-Type-Options": "nosniff",
        "X-Drawio-Warnings": "true" if warnings else "false",
    })
