FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

WORKDIR /app

# Non-root runtime user, created before any copies (see translation-server's Dockerfile);
# the default usage-log directory it must own (UsageLogConfig.path default)
RUN groupadd --gid 1000 app \
 && useradd --uid 1000 --gid app --home-dir /app --shell /usr/sbin/nologin app \
 && mkdir -p /var/log/mcp-devops \
 && chown app:app /var/log/mcp-devops

# Install dependencies before copying source for layer caching
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY mcp_devops/ ./mcp_devops/
RUN uv sync --frozen --no-dev

ENV PATH="/app/.venv/bin:$PATH"

USER app

EXPOSE 4200

CMD ["python", "-m", "mcp_devops.main", "--transport", "http"]
