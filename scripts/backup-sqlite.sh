#!/usr/bin/env bash
# WAL-safe online SQLite backup for OpsNexus (with SHA-256 sidecar & integrity check).
# Never copy an active WAL-mode SQLite file using raw `cp`.
set -euo pipefail

DB_PATH="${OPSNEXUS_DB_PATH:-./data/opsnexus.db}"
BACKUP_DIR="${OPSNEXUS_BACKUP_DIR:-./data/backups}"
RETENTION="${OPSNEXUS_BACKUP_RETENTION_COUNT:-7}"
PYTHON_BIN="${PYTHON_BIN:-python3}"

if [[ -d "backend/.venv/bin" ]]; then
  PYTHON_BIN="backend/.venv/bin/python"
fi

PYTHONPATH="${PYTHONPATH:-backend}" "$PYTHON_BIN" - "$DB_PATH" "$BACKUP_DIR" "$RETENTION" <<'PY'
import json
import sys
from app.db import backup_sqlite_db

db_path, backup_dir, retention = sys.argv[1], sys.argv[2], int(sys.argv[3])
result = backup_sqlite_db(db_path, backup_dir, retention_count=retention)
print(json.dumps(result, indent=2))
PY
