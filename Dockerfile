# The whole app in one image: web UI, API, SQLite and the vector DB.
# The Decider model is not included; it runs on the host (see docker-compose.yml).

FROM node:24-slim AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY frontend ./
RUN npm run build

FROM python:3.12-slim-bookworm AS packages
WORKDIR /app
RUN pip install --no-cache-dir "poetry>=2.0,<3.0"
COPY pyproject.toml poetry.lock poetry.toml ./
RUN poetry install --only main --extras postgres --no-root --no-interaction --no-cache

FROM python:3.12-slim-bookworm
WORKDIR /app
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_HOST=0.0.0.0 \
    APP_PORT=8080 \
    FAKE_DECIDER=1
RUN useradd --create-home --uid 1000 app && mkdir .data && chown app .data
COPY --from=packages /app/.venv ./.venv
COPY backend/__init__.py backend/config.py ./backend/
COPY backend/rag ./backend/rag
COPY backend/decider ./backend/decider
COPY backend/guard ./backend/guard
USER app
# Download the embedding model once, so the container starts without the internet.
RUN python -c "from backend.rag.embeddings import MiniLmEmbedder; MiniLmEmbedder().embed(['ready'])"
COPY config ./config
COPY data ./data
COPY backend ./backend
COPY --from=ui /ui/dist ./frontend/dist
VOLUME ["/app/.data"]
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=4)"
CMD ["sh", "-c", "python -m backend.rag.ingest && exec python -m backend.main --no-browser"]
