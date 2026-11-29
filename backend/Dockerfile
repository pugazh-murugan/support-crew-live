# syntax=docker/dockerfile:1
FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    APP_ENV=production

WORKDIR /app

# Playwright's bundled Node driver needs libatomic, which the slim image lacks.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libatomic1 ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Dependencies first so code changes don't invalidate this (large) layer.
COPY requirements.txt .
RUN pip install -r requirements.txt

# Chromium + its system libraries for the Playwright portal crawler/search.
RUN playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/*

# Unprivileged runtime user; writable dirs for the vector DB, uploads and the text log.
RUN useradd --system --uid 10001 --create-home app \
    && mkdir -p /app/data/lancedb /app/data/uploads /app/logs \
    && chown -R app:app /app /ms-playwright

COPY --chown=app:app app ./app
COPY --chown=app:app sample_docs ./sample_docs

USER app
VOLUME ["/app/data", "/app/logs"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status == 200 else 1)"

# One worker on purpose: the live event bus (SSE) and rate limiter are in-process memory.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", \
     "--proxy-headers", "--forwarded-allow-ips", "*", "--no-server-header"]
