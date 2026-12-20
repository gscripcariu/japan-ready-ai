# Single-container build: static website + API on one port.
# Hugging Face Spaces (sdk: docker) builds this file automatically; it listens on 7860.

FROM node:22-slim AS web
WORKDIR /web
COPY apps/web/package.json apps/web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY apps/web ./
ENV NEXT_OUTPUT=export NEXT_PUBLIC_API_URL=/api NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    JRA_MODE=auto SEARCH_PROVIDER=seed STORAGE_BACKEND=supabase \
    LOCAL_STORE_PATH=/tmp/jra_store.json CORS_ORIGINS=http://localhost:7860
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY agents agents
COPY apps/__init__.py apps/__init__.py
COPY apps/api apps/api
COPY core core
COPY integrations integrations
COPY data/seeds data/seeds
COPY server.py .
COPY --from=web /web/out web_dist
RUN useradd --create-home --uid 1000 app && chown -R app /app
USER app
EXPOSE 7860
CMD ["sh", "-c", "uvicorn server:app --host 0.0.0.0 --port ${PORT:-7860}"]
