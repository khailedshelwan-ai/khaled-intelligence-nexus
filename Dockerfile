# Repo-root image so a host (Fly.io) can build the API without a subdirectory setting.
# The same service can be built from apps/api/Dockerfile.
FROM python:3.12-slim

WORKDIR /srv
RUN apt-get update \
    && apt-get install -y --no-install-recommends libxml2 libxslt1.1 \
    && rm -rf /var/lib/apt/lists/*

COPY apps/api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY apps/api /srv

ENV PYTHONUNBUFFERED=1 \
    KOSINT_DATA_DIR=/data
RUN mkdir -p /data
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
