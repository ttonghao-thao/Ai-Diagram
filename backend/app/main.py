"""FastAPI application, official MCP lifecycle and static workbench."""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import diagrams as diagrams_api
from app.api import imports as imports_api
from app.api import patches as patches_api
from app.api import materials as materials_api
from app.api import native as native_api
from app.config import get_settings
from app.llm.adapter import build_adapter
from app.schemas.api import ApiException, ApiError, ApiErrorBody, ErrorCode, new_request_id
from app.services.drawio_tools import DrawioTools
from app.services.materials import MaterialService
from app.services.mcp import DrawioMcp, request_id, tool_calls
from app.storage.db import Database
from app.storage.versions import VersionStore


def create_app(settings=None) -> FastAPI:
    settings = settings or get_settings()
    settings.ensure_dirs()

    mcp = DrawioMcp(settings.drawio_mcp_root, settings.mcp_timeout_seconds, settings.max_drawio_upload_bytes)

    @asynccontextmanager
    async def lifespan(app):
        try:
            await mcp.start()
            yield
        finally:
            await mcp.close()

    app = FastAPI(title="AI Diagram Studio", version="1.2.0", docs_url="/api/docs",
                  openapi_url="/api/openapi.json", lifespan=lifespan)
    app.state.settings = settings
    app.state.db = Database(settings.database_path)
    app.state.version_store = VersionStore(settings.storage_root, app.state.db)
    app.state.mcp = mcp
    app.state.drawing = DrawioTools(mcp, settings.max_xml_cells)
    app.state.materials = MaterialService(app.state.db, mcp)
    app.state.drawing_tokens = imports_api.PreviewTokenStore()
    app.state.llm_adapter_factory = build_adapter

    @app.middleware("http")
    async def envelope_middleware(request: Request, call_next):
        request.state.requestId = new_request_id()
        trace = request_id.set(request.state.requestId)
        calls = tool_calls.set([])
        try:
            response = await call_next(request)
        finally:
            tool_calls.reset(calls)
            request_id.reset(trace)
        response.headers["X-Request-Id"] = request.state.requestId
        return response

    @app.exception_handler(ApiException)
    async def domain_error_handler(request: Request, exc: ApiException) -> JSONResponse:
        details = exc.details.copy()
        if calls := tool_calls.get():
            details.setdefault("toolCalls", calls)
        confirmation = exc.code in {ErrorCode.AMBIGUOUS_RELATION, ErrorCode.SHAPE_CONFIRMATION_REQUIRED,
                                    ErrorCode.VISUAL_CONFIRMATION_REQUIRED}
        if calls or confirmation or exc.code == ErrorCode.LAYOUT_CONFLICT:
            details.setdefault("status", "NEEDS_CONFIRMATION" if confirmation else "FAILED")
        body = ApiError(
            requestId=getattr(request.state, "requestId", new_request_id()),
            error=ApiErrorBody(code=exc.code, message=exc.message, details=details or None),
        )
        return JSONResponse(status_code=exc.status_code, content=body.model_dump())

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        body = ApiError(
            requestId=getattr(request.state, "requestId", new_request_id()),
            error=ApiErrorBody(
                code=ErrorCode.SCHEMA_INVALID,
                message="request body failed validation",
                details={"errors": [e.get("msg", str(e)) for e in exc.errors()][:10]},
            ),
        )
        return JSONResponse(status_code=400, content=body.model_dump())

    @app.exception_handler(Exception)
    async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
        body = ApiError(
            requestId=getattr(request.state, "requestId", new_request_id()),
            error=ApiErrorBody(code=ErrorCode.INTERNAL_ERROR, message=f"unexpected error: {type(exc).__name__}"),
        )
        return JSONResponse(status_code=500, content=body.model_dump())

    @app.get("/health")
    async def root_health() -> JSONResponse:
        ready = mcp.ready
        return JSONResponse({"status": "ok" if ready else "unavailable", "rendererAvailable": ready,
                             "drawioMcp": mcp.health()}, status_code=200 if ready else 503)

    app.include_router(diagrams_api.router)
    app.include_router(imports_api.router)
    app.include_router(patches_api.router)
    app.include_router(materials_api.router)
    app.include_router(native_api.router)

    # Static frontend (built React admin console) — mounted last so /api and
    # /health take precedence. Missing dist simply omits the UI.
    frontend_dist: Path = settings.frontend_dist
    if (frontend_dist / "index.html").is_file():
        app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")

    return app


app = create_app()
