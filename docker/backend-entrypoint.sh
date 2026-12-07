#!/bin/sh
# Wait for the database, apply migrations, seed reference data and the first admin, then serve.
set -e
cd /app/backend

python - <<'EOF'
import sys, time
from sqlalchemy import create_engine, text
from config import settings

engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True)
for attempt in range(60):
    try:
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
        sys.exit(0)
    except Exception as e:
        print(f"Waiting for database ({e.__class__.__name__})...", flush=True)
        time.sleep(2)
sys.exit("Database not reachable after 120s")
EOF

alembic upgrade head

# Creates the admin only if it doesn't exist; a generated password is printed once to the log
set --
if [ -n "$ADMIN_PASSWORD" ]; then set -- --admin-password "$ADMIN_PASSWORD"; fi
python /app/scripts/seed_data.py --admin-user "${ADMIN_USERNAME:-admin}" --admin-email "${ADMIN_EMAIL:-admin@example.com}" "$@"

# One worker: the APScheduler jobs run in-process and would be duplicated by extra workers.
# nginx is the only client and overwrites X-Forwarded-For, so trusting forwarded headers is safe.
exec uvicorn main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips '*' --no-server-header
