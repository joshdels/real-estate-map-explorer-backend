FROM ghcr.io/astral-sh/uv:0.9.18 AS uv

FROM python:3.12.12-slim-trixie AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"

RUN apt-get update \
    && apt-get install --no-install-recommends -y gdal-bin libgeos-c1v5 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY --from=uv /uv /uvx /bin/
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .
RUN uv sync --frozen --no-dev \
    && chmod +x /app/.docker/start-production.sh \
    && useradd --create-home --uid 10001 app \
    && chown -R app:app /app

USER app
EXPOSE 10000
CMD ["/app/.docker/start-production.sh"]
