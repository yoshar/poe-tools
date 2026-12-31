FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv

COPY requirements.txt requirements-dev.txt ./
# INSTALL_DEV=1 adds pytest for the local Docker setup; hosts build without it.
ARG INSTALL_DEV=0
RUN pip install --no-cache-dir -r requirements.txt \
 && if [ "$INSTALL_DEV" = "1" ]; then pip install --no-cache-dir -r requirements-dev.txt; fi

COPY . .

EXPOSE 8000
# Migrate, then serve. Connections stay open longer than cloudflare/worker.ts lets the app idle: it reuses them, and a request
# sent just as the app closes one is lost.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --timeout-keep-alive 660"]
