FROM node:22-bookworm-slim AS build
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates openssl \
    && rm -rf /var/lib/apt/lists/*
COPY deploy/install-drawio-mcp.sh /tmp/install-drawio-mcp.sh
COPY deploy/vendor/ /tmp/vendor/
RUN sh /tmp/install-drawio-mcp.sh /opt/drawio-mcp
WORKDIR /studio/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
COPY fixtures/templates/multi_site_network.graph.json /studio/fixtures/templates/
RUN npm run build

FROM node:22-bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates python3 python3-venv \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /studio
COPY backend/requirements.txt /tmp/requirements.txt
RUN python3 -m venv /opt/studio-venv \
    && /opt/studio-venv/bin/pip install --no-cache-dir -r /tmp/requirements.txt \
    && mkdir -p /data/storage /data/logs
COPY --from=build /opt/drawio-mcp /opt/drawio-mcp
COPY --from=build /studio/frontend/dist /studio/frontend/dist
COPY backend/app /studio/backend/app
COPY contracts /studio/contracts
COPY deploy/drawio-offline.mjs deploy/logging.json /studio/deploy/
COPY assets /studio/assets

ENV STORAGE_ROOT=/data/storage \
    DATABASE_PATH=/data/storage/studio.db \
    LLM_ENABLED=false \
    LLM_PROVIDER=mock \
    DRAWIO_MCP_ROOT=/opt/drawio-mcp \
    FRONTEND_DIST=/studio/frontend/dist

VOLUME ["/data/storage"]
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=4s --start-period=20s --retries=3 \
  CMD python3 -c "import urllib.request,sys;sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=3).status==200 else 1)"

WORKDIR /studio/backend
CMD ["/opt/studio-venv/bin/python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--log-config", "/studio/deploy/logging.json"]
