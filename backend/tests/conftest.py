"""Shared temporary Studio state and automatically started official MCP servers."""
from __future__ import annotations

import base64
import json
import zlib
from pathlib import Path
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, REPO_ROOT
from app.main import create_app


def make_settings(tmp_path: Path, **overrides) -> Settings:
    defaults = dict(
        llm_enabled=False,
        llm_provider="mock",
        llm_base_url="",
        llm_api_key="",
        llm_model="",
        llm_timeout_seconds=5,
        llm_max_retries=1,
        storage_root=tmp_path / "storage",
        database_path=tmp_path / "storage/studio.db",
        max_drawio_upload_bytes=10 * 1024 * 1024,
        max_xml_cells=5000,
        frontend_dist=tmp_path / "frontend-dist-missing",
    )
    defaults.update(overrides)
    return Settings(**defaults)


@pytest.fixture
def app_client(tmp_path):
    app = create_app(make_settings(tmp_path))
    with TestClient(app) as client:
        yield client, app


def load_fixture(name: str) -> dict:
    return json.loads((REPO_ROOT / "fixtures" / name).read_text(encoding="utf-8"))


def compressed_page(xml: str) -> str:
    encoder = zlib.compressobj(wbits=-15)
    raw = encoder.compress(quote(xml, safe="!~*'()").encode()) + encoder.flush()
    return base64.b64encode(raw).decode("ascii")
