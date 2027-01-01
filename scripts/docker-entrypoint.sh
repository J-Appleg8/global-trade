#!/usr/bin/env bash
set -euo pipefail

cd /app/frontend
npm run build

cd /app/backend
COUNT="$(python - <<'PY'
from db import apply_schema, get_conn

apply_schema()
with get_conn() as conn:
    row = conn.execute("SELECT COUNT(*) AS n FROM trade_obs").fetchone()
print(row["n"])
PY
)"

if [[ "${COUNT}" == "0" ]]; then
  if [[ -n "${COMTRADE_API_KEY:-}" ]]; then
    python load_bounded.py
  else
    echo "COMTRADE_API_KEY is missing; skip live load"
  fi
fi

exec python -m uvicorn app:app --host 0.0.0.0 --port 8000
