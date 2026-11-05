FROM node:22-alpine AS web
WORKDIR /build
COPY apps/web/package*.json ./
RUN npm ci
COPY apps/web/ ./
RUN npm run build

FROM ghcr.io/astral-sh/uv:0.11.21 AS uv
FROM python:3.12-slim AS runtime
COPY --from=uv /uv /uvx /bin/
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_PROJECT_ENVIRONMENT=/opt/venv PORT=10000
WORKDIR /srv
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev
COPY apps/api/ ./apps/api/
COPY packages/ ./packages/
COPY --from=web /build/dist ./static/
ENV STATIC_DIR=/srv/static PATH=/opt/venv/bin:$PATH
RUN useradd --create-home app
USER app
EXPOSE 10000
CMD ["sh", "-c", "exec uvicorn apps.api.app.main:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1"]
