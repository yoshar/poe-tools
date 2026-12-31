FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv

# pg_dump for /internal/backup. It must not be older than the database server; Debian 13 ships 17.
RUN apt-get update && apt-get install -y --no-install-recommends postgresql-client && rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements-dev.txt ./
# INSTALL_DEV=1 adds pytest for the local Docker setup; hosts build without it.
ARG INSTALL_DEV=0
RUN pip install --no-cache-dir -r requirements.txt \
 && if [ "$INSTALL_DEV" = "1" ]; then pip install --no-cache-dir -r requirements-dev.txt; fi

COPY . .

EXPOSE 8000
# Migrate, then serve.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
