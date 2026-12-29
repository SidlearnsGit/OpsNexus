# Stage 1: build dependency wheels
FROM python:3.12-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build
COPY requirements.txt .
RUN pip install --prefix=/install -r requirements.txt

# Stage 2: minimal non-root runtime image
FROM python:3.12-slim AS runtime

LABEL org.opencontainers.image.title="OpsNexus Backend" \
      org.opencontainers.image.authors="Sridhar Nadhannagaru" \
      org.opencontainers.image.source="https://github.com/SidlearnsGit/OpsNexus" \
      org.opencontainers.image.licenses="MIT"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OPSNEXUS_DB_PATH=/data/opsnexus.db \
    OPSNEXUS_ENV=production

RUN groupadd --gid 10001 opsnexus \
    && useradd --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin opsnexus \
    && mkdir -p /app /data \
    && chown -R opsnexus:opsnexus /app /data

COPY --from=builder /install /usr/local
WORKDIR /app
COPY --chown=opsnexus:opsnexus app ./app

USER 10001:10001
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=3)" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
