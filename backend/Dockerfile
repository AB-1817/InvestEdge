# InvestEdge API image. Build context: ./backend
# Dependencies are installed from backend/requirements.txt, which is exported from uv.lock
# (`uv export --frozen --no-dev --no-hashes --no-emit-project`). Do not edit it by hand.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080 \
    EMBEDDING_CACHE_DIR=/opt/models

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd -g 10001 appgroup && useradd -u 10001 -g appgroup -s /usr/sbin/nologin -m appuser

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir -r requirements.txt

# Bake the embedding model into the image: the app refuses to start without it in production,
# and downloading it at cold start would add seconds to every new instance.
RUN python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5', cache_dir='/opt/models')" \
    && chown -R appuser:appgroup /opt/models

COPY --chown=appuser:appgroup . /app/

USER appuser
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD curl -fsS http://localhost:${PORT}/healthz || exit 1

# Cloud Run injects $PORT. The Arq worker (python -m arq jobs.WorkerSettings) is a separate service.
CMD exec uvicorn main:app --host 0.0.0.0 --port ${PORT}
