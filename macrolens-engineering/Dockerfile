# Single-container deployment template. Implementation sources and lockfiles required.
FROM node:22-alpine AS ui
WORKDIR /build/apps/web
COPY apps/web/package*.json ./
RUN npm ci
COPY apps/web/ ./
RUN npm run build

FROM python:3.12-slim AS app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=10000
WORKDIR /srv
COPY apps/api/requirements.txt /srv/requirements.txt
RUN pip install --no-cache-dir -r /srv/requirements.txt
COPY apps/api/ /srv/apps/api/
COPY packages/ /srv/packages/
COPY --from=ui /build/apps/web/dist /srv/static
EXPOSE 10000
CMD ["sh", "-c", "exec uvicorn apps.api.app.main:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1"]
