FROM node:22-bookworm-slim AS node

FROM python:3.12-slim-bookworm

COPY --from=node /usr/local /usr/local

WORKDIR /app

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

COPY frontend/package.json frontend/package-lock.json /app/frontend/
RUN cd /app/frontend && npm ci

COPY backend /app/backend
COPY frontend /app/frontend
COPY scripts/docker-entrypoint.sh /app/scripts/docker-entrypoint.sh
RUN chmod +x /app/scripts/docker-entrypoint.sh

ENV DATABASE_URL=postgresql://trade:trade@postgres:5432/global_trade
ENV PYTHONUNBUFFERED=1

EXPOSE 8000

ENTRYPOINT ["/app/scripts/docker-entrypoint.sh"]
