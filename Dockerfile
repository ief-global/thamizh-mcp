# Thamizh MCP: one image for every head. By default it runs the alpha REST API, which refuses to start
# without a tokens file. Running it as a service: deploy/docker/compose.yml and docs/runbook-alpha.md.
#
#   docker build -t thamizh-mcp:local .
#   docker run --rm thamizh-mcp:local thamizh-api-token dev-1                # make an invite
#   docker run --rm -i thamizh-mcp:local thamizh-mcp                         # MCP server over stdio
#   docker run --rm -p 127.0.0.1:8080:8080 thamizh-mcp:local thamizh-web     # web UI
#
# Check a build with scripts/container_smoke.sh.

FROM python:3.14-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
# Dependencies first, exactly as locked, so a code change does not reinstall them.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --extra web --no-install-project
# The project is installed in place (editable). config.py finds data/ relative to the source tree, so a
# normal install would look for it inside site-packages and find nothing.
COPY README.md ./
COPY src ./src
RUN uv sync --frozen --no-dev --extra web && python -m compileall -q src

FROM python:3.14-slim
# `foma`, NOT `foma-bin`, which is an empty transitional package (see CLAUDE.md gotchas).
RUN apt-get -o Acquire::Retries=5 update \
    && apt-get -o Acquire::Retries=5 install -y --no-install-recommends foma \
    && rm -rf /var/lib/apt/lists/*
# The code stays owned by root. Only the store folder is writable, for the web and MCP heads; the API
# never opens a store.
RUN useradd --system --uid 10001 --user-group --no-create-home --shell /usr/sbin/nologin thamizh \
    && install -d -o thamizh -g thamizh /var/lib/thamizh
WORKDIR /app
COPY --from=build /app ./
# The image redistributes foma, Debian and the Python packages: NOTICE says where each licence is.
COPY LICENSE NOTICE LICENSING.md ./
COPY licenses ./licenses
COPY schemas ./schemas
COPY data ./data
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    THAMIZH_DB=/var/lib/thamizh/knowledge.sqlite3 \
    THAMIZH_API_HOST=0.0.0.0 THAMIZH_WEB_HOST=0.0.0.0
ARG REVISION=unknown
LABEL org.opencontainers.image.source="https://github.com/ief-global/thamizh-mcp" \
      org.opencontainers.image.revision="$REVISION"
USER thamizh
EXPOSE 8090
CMD ["thamizh-api"]
