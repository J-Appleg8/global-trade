#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if ! pg_isready -h 127.0.0.1 -p 5432 >/dev/null 2>&1; then
  sudo pg_ctlcluster 16 main start
fi

if [[ ! -x .venv/bin/python ]]; then
  python3 -m venv .venv
  .venv/bin/pip install -r backend/requirements.txt
fi

if [[ ! -d frontend/node_modules ]]; then
  (cd frontend && npm install)
fi

(cd frontend && npm run build)

COUNT="$(PGPASSWORD=trade psql -h 127.0.0.1 -U trade -d global_trade -tAc 'SELECT COUNT(*) FROM trade_obs' 2>/dev/null || echo 0)"
if [[ "${COUNT}" == "0" ]]; then
  (cd backend && PYTHONUNBUFFERED=1 ../.venv/bin/python ingest.py)
fi

cd backend
exec ../.venv/bin/uvicorn app:app --host 0.0.0.0 --port 8000
