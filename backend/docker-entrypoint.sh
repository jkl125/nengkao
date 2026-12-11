#!/bin/sh
set -eu

if [ -z "${DATABASE_URL:-}" ]; then
  echo "DATABASE_URL is required" >&2
  exit 1
fi

python - <<'PY'
import os
import time

from sqlalchemy import create_engine, text

url = os.environ["DATABASE_URL"]
engine = create_engine(url, pool_pre_ping=True)
for attempt in range(1, 31):
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        print("database ready")
        break
    except Exception as exc:
        print(f"database not ready ({attempt}/30): {type(exc).__name__}", flush=True)
        time.sleep(2)
else:
    raise SystemExit("database not ready after 30 attempts")
PY

case "${DATABASE_URL}" in
  sqlite*) echo "SQLite mode: skip alembic (app lifespan uses create_all)" ;;
  *) alembic upgrade head ;;
esac

if [ "$#" -gt 0 ]; then
  exec "$@"
fi

exec uvicorn app.main:app --host 0.0.0.0 --port 8000