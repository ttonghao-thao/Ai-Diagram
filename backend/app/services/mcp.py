"""Own the pinned official MCP stdio sessions for the FastAPI lifespan."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import tempfile
import time
from contextvars import ContextVar
from pathlib import Path

from jsonschema.validators import validator_for
from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import stdio_client

from app.config import REPO_ROOT
from app.schemas.api import ApiException, ErrorCode

REVISION = "b7941af5541ba45edb72d6db164302294bf6cb40"
SERVERS = {
    "tool": ("drawio-mcp", "1.13.1", "mcp-tool-server", (), frozenset({
        "search_shapes", "get_drawio_reference", "open_drawio_xml", "open_drawio_csv",
        "open_drawio_mermaid", "list_pages", "get_page", "set_page",
    })),
    "app": ("drawio-mcp-app", "1.11.0", "mcp-app-server", ("--stdio",), frozenset({
        "create_diagram", "create_semantic_diagram", "search_shapes", "get_drawio_reference",
    })),
}
request_id: ContextVar[str] = ContextVar("mcp_request_id", default="startup")
tool_calls: ContextVar[list | None] = ContextVar("mcp_tool_calls", default=None)
logger = logging.getLogger(__name__)
logging.getLogger("mcp").setLevel(logging.CRITICAL)


def unavailable() -> ApiException:
    return ApiException(ErrorCode.RENDERER_UNAVAILABLE, "官方 drawio-mcp 服务尚未就绪")


def failed(tool: str, message: str = "官方 drawio-mcp 工具执行失败") -> ApiException:
    return ApiException(ErrorCode.RENDERER_FAILED, message, {"tool": tool})


def _digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class _Server:
    def __init__(self, name: str, root: Path, work: Path, timeout: int, response_limit: int) -> None:
        self.name = name
        self.root = root
        self.work = work
        self.timeout = timeout
        self.response_limit = response_limit
        self.session: ClientSession | None = None
        self._incoming = None
        self.validators: dict = {}
        self._reset = asyncio.Event()
        self._initial = asyncio.Event()
        self._lock = asyncio.Lock()
        self._closing = False
        self._task: asyncio.Task | None = None

    @property
    def ready(self) -> bool:
        return self.session is not None and self._incoming.statistics().open_send_streams > 0

    def _parameters(self) -> StdioServerParameters:
        _, _, folder, args, _ = SERVERS[self.name]
        offline = REPO_ROOT / "deploy/drawio-offline.mjs"
        return StdioServerParameters(command="node", args=[
            "--permission", f"--allow-fs-read={offline}", f"--allow-fs-read={self.root}",
            f"--allow-fs-read={self.work}", f"--allow-fs-write={self.work}", "--import", offline.as_uri(),
            str(self.root / folder / "src/index.js"), *args,
        ], cwd=self.root, env={
            "DRAWIO_BROWSER": "off", "DRAWIO_ICON_SERVICE_URL": "off", "DRAWIO_CONVERT": "on",
            "DRAWIO_SEMANTIC_TYPES": "on", "DRAWIO_ELK_URL": str(self.root / "drawio-elk.min.js"),
            "XDG_CACHE_HOME": str(self.root / "empty-cache"),
        })

    async def _discover(self, session: ClientSession) -> dict:
        name, version, _, _, required = SERVERS[self.name]
        info = (await session.initialize()).serverInfo
        if (info.name, info.version) != (name, version):
            raise ValueError("unexpected MCP server identity")
        listed = await session.list_tools()
        tools = {tool.name: tool for tool in listed.tools}
        if listed.nextCursor or not required <= tools.keys():
            raise ValueError("required official MCP tools missing")
        validators = {}
        for key in required:
            schema = tools[key].inputSchema
            cls = validator_for(schema)
            cls.check_schema(schema)
            validators[key] = cls(schema)
        return validators

    async def _invoke(self, session: ClientSession, tool: str, args: dict) -> types.CallToolResult:
        started = time.monotonic()
        outcome = "cancelled"
        output_hash, size = None, None
        try:
            result = await session.call_tool(tool, args)
            payload = result.model_dump(mode="json", exclude_none=True)
            serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()
            size = len(serialized)
            if size > self.response_limit:
                raise failed(tool, "官方 drawio-mcp 响应超过大小限制")
            output_hash = hashlib.sha256(serialized).hexdigest()
            if result.isError:
                raise failed(tool)
            outcome = "ok"
            return result
        except asyncio.CancelledError:
            outcome = "interrupted"
            raise
        except Exception as exc:
            outcome = exc.code if isinstance(exc, ApiException) else type(exc).__name__
            raise
        finally:
            operation = args.get("postLayout") or args.get("routing") or "default"
            duration = round((time.monotonic() - started) * 1000)
            version = SERVERS[self.name][1]
            input_hash = _digest(args)
            logger.info("mcp_tool request_id=%s server=%s tool=%s operation=%s result=%s duration_ms=%d "
                        "version=%s input_sha256=%s output_sha256=%s output_bytes=%s",
                        request_id.get(), self.name, tool, operation, outcome, duration, version, input_hash, output_hash, size)
            if (trace := tool_calls.get()) is not None:
                trace.append({"server": self.name, "version": version, "tool": tool, "operation": operation,
                              "result": outcome, "durationMs": duration, "inputSha256": input_hash,
                              "outputSha256": output_hash, "outputBytes": size})

    async def _warm_up(self, session: ClientSession) -> None:
        from app.services.drawio_tools import xml_from_link

        if self.name == "tool":
            sample = ('<mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>'
                      '<mxCell id="a" vertex="1" parent="1"><mxGeometry x="0" y="0" width="60" height="40" as="geometry"/></mxCell>'
                      '<mxCell id="b" vertex="1" parent="1"><mxGeometry x="200" y="0" width="60" height="40" as="geometry"/></mxCell>'
                      '<mxCell id="c" edge="1" parent="1" source="a" target="b"><mxGeometry relative="1" as="geometry"/></mxCell>'
                      '</root></mxGraphModel>')
            for options in ({"postLayout": "elk"}, {"routing": "libavoid"}):
                result = await self._invoke(session, "open_drawio_xml", {"content": sample, **options})
                response = text_blocks(result, "open_drawio_xml")[0]
                xml = xml_from_link(response, 64 * 1024)
                marker = b"libavoidRouting=1" if "routing" in options else b"orthogonalEdgeStyle"
                if marker not in xml:
                    raise ValueError("official layout probe failed")
            result = await self._invoke(session, "search_shapes", {"query": "cisco router", "limit": 1})
            if not text_blocks(result, "search_shapes")[0].startswith("["):
                raise ValueError("official shape search probe failed")
        else:
            result = await self._invoke(session, "create_diagram", {"mermaid": "flowchart TD\nA-->B"})
            if '"xml":' not in text_blocks(result, "create_diagram")[0]:
                raise ValueError("official source conversion probe failed")

    async def _run(self) -> None:
        while not self._closing:
            self._reset.clear()
            try:
                if (self.root / "AI_DIAGRAM_UPSTREAM_REVISION").read_text().strip() != REVISION:
                    raise ValueError("unexpected drawio-mcp source revision")
                with open(os.devnull, "w") as stderr:
                    async with stdio_client(self._parameters(), errlog=stderr) as (incoming, outgoing):
                        async with ClientSession(incoming, outgoing) as session:
                            async with asyncio.timeout(15):
                                validators = await self._discover(session)
                                await self._warm_up(session)
                                await session.send_ping()
                            self.validators = validators
                            self._incoming = incoming
                            self.session = session
                            logger.info("mcp_ready server=%s version=%s protocol=stdio tools=%s revision=%s",
                                        self.name, SERVERS[self.name][1], ",".join(sorted(validators)), REVISION)
                            self._initial.set()
                            try:
                                while not self._reset.is_set():
                                    try:
                                        await asyncio.wait_for(self._reset.wait(), timeout=3)
                                    except TimeoutError:
                                        if not self._lock.locked():
                                            async with self._lock, asyncio.timeout(3):
                                                await session.send_ping()
                            finally:
                                self.session = None
                                self._incoming = None
            except Exception as exc:
                logger.warning("mcp_disconnected server=%s reason=%s", self.name, type(exc).__name__)
            finally:
                self._initial.set()
            if not self._closing:
                await asyncio.sleep(1)

    async def start(self) -> None:
        self._task = asyncio.create_task(self._run())
        await self._initial.wait()

    async def close(self) -> None:
        self._closing = True
        self._reset.set()
        if self._task is not None:
            await self._task

    def _disconnect(self, session: ClientSession) -> None:
        if self.session is session:
            self.session = None
            self._reset.set()

    async def call(self, tool: str, args: dict) -> types.CallToolResult:
        session = None
        try:
            async with asyncio.timeout(self.timeout):
                async with self._lock:
                    session = self.session
                    if not self.ready:
                        raise unavailable()
                    validator = self.validators[tool]
                    if not validator.is_valid(args):
                        raise ApiException(ErrorCode.SCHEMA_INVALID, "参数不符合官方 MCP 工具契约", {"tool": tool})
                    return await self._invoke(session, tool, args)
        except TimeoutError as exc:
            if session is not None:
                self._disconnect(session)
            logger.warning("mcp_timeout request_id=%s server=%s tool=%s", request_id.get(), self.name, tool)
            raise ApiException(ErrorCode.DRAWIO_MCP_TIMEOUT, "官方 drawio-mcp 调用超时", {"tool": tool}) from exc
        except ApiException:
            raise
        except Exception as exc:
            if session is not None:
                self._disconnect(session)
            raise unavailable() from exc


class DrawioMcp:
    def __init__(self, root: Path, timeout: int, xml_limit: int) -> None:
        self.root = root.resolve()
        self.timeout = max(1, timeout)
        self.xml_limit = xml_limit
        self.servers: dict[str, _Server] = {}

    @property
    def ready(self) -> bool:
        return bool(self.servers) and all(server.ready for server in self.servers.values())

    def require_ready(self) -> None:
        if not self.ready:
            raise unavailable()

    async def start(self) -> None:
        self._temporary = tempfile.TemporaryDirectory(prefix="studio-mcp-")
        self.work = Path(self._temporary.name).resolve()
        self.servers = {name: _Server(name, self.root, self.work, self.timeout, self.xml_limit * 6)
                        for name in SERVERS}
        await asyncio.gather(*(server.start() for server in self.servers.values()))

    async def close(self) -> None:
        if self.servers:
            await asyncio.gather(*(server.close() for server in self.servers.values()))
            self.servers.clear()
            self._temporary.cleanup()

    async def call(self, server: str, tool: str, args: dict) -> types.CallToolResult:
        self.require_ready()
        if tool not in SERVERS[server][4]:
            raise ValueError("unexpected drawio-mcp tool name")
        return await self.servers[server].call(tool, args)

    def health(self) -> dict:
        return {name: {"ready": name in self.servers and self.servers[name].ready,
                       "version": spec[1], "transport": "stdio"} for name, spec in SERVERS.items()}


def text_blocks(result: types.CallToolResult, tool: str) -> list[str]:
    blocks = [item.text for item in result.content if isinstance(item, types.TextContent)]
    if not blocks:
        raise failed(tool, "官方 drawio-mcp 未返回文本结果")
    return blocks
