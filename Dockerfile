# Packaging layer for the no-spend Wave 78 hosted test. Application files are unchanged.
FROM node:20-alpine AS web_build
WORKDIR /web
COPY apps/web/package.json apps/web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY apps/web/ ./
RUN npm run build

FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app:/app/apps/api:/app/apps/worker:/app/packages/domain:/app/packages/contracts:/app/packages/policies:/app/packages/providers:/app/packages/persona:/app/packages/helpers:/app/packages/jobs:/app/packages/voice

WORKDIR /app

# PostgreSQL 16 client tools are used only by the guarded, non-destructive
# one-time migration path from Render PostgreSQL to the Neon destination.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl gnupg \
    && install -d /usr/share/keyrings \
    && curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc | gpg --dearmor -o /usr/share/keyrings/postgresql.gpg \
    && . /etc/os-release \
    && echo "deb [signed-by=/usr/share/keyrings/postgresql.gpg] https://apt.postgresql.org/pub/repos/apt ${VERSION_CODENAME}-pgdg main" > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client-16 \
    && apt-get install -y --no-install-recommends ffmpeg \
    && apt-get purge -y --auto-remove curl gnupg \
    && rm -rf /var/lib/apt/lists/*

ENV PATH="/usr/lib/postgresql/16/bin:${PATH}"

COPY requirements.txt requirements-constraints.txt /app/
RUN python -m pip install --upgrade pip && pip install -r /app/requirements.txt -c /app/requirements-constraints.txt

COPY --from=web_build /web/dist /app/web-dist
COPY apps/api /app/apps/api
COPY apps/worker /app/apps/worker
COPY packages /app/packages
COPY migrations /app/migrations
COPY pilot_ingress.py /app/pilot_ingress.py
COPY infra/backup /app/infra/backup

RUN useradd --create-home --uid 10001 appuser
USER 10001:10001
EXPOSE 8000
# Start the pilot in locked, text-only mode. No worker, scheduled jobs, account migrations or tools are enabled.
ENV APP_ENV=production PORT=8000 COOKIE_SECURE=true \
    UNIFIED_WEB_DIST=/app/web-dist \
    A30_LOCKDOWN=true A30_REQUIRE_REGISTRATION_CODE=true \
    A30_TEXT_ONLY_PILOT=true A30_PILOT_DURABLE_TELEGRAM=true A30_PILOT_RECEIPT_STORE=postgres \
    A30_WORKER_DISABLED=true A30_EMBEDDED_WORKER=false \
    A30_PUBLIC_PROVIDER_LOOKUPS=false A30_MONITORS_ENABLED=false
CMD ["uvicorn", "pilot_ingress:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
