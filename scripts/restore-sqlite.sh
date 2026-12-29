#!/usr/bin/env bash
# Safe SQLite restore for OpsNexus with SHA-256 checksum & PRAGMA integrity verification.
set -euo pipefail

if [[ $# -lt 1 ]]; then
  echo "Usage: $0 <backup-file.db> [target-db-path]" >&2
  exit 1
fi

BACKUP_FILE="$1"
TARGET_DB="${2:-${OPSNEXUS_DB_PATH:-./data/opsnexus.db}}"
PYTHON_BIN="${PYTHON_BIN:-python3}"

if [[ -d "backend/.venv/bin" ]]; then
  PYTHON_BIN="backend/.venv/bin/python"
fi

echo "WARNING: Stop the OpsNexus backend writer before restoring into ${TARGET_DB}."
PYTHONPATH="${PYTHONPATH:-backend}" "$PYTHON_BIN" - "$BACKUP_FILE" "$TARGET_DB" <<'PY'
import json
import sys
from app.db import restore_sqlite_db

result = restore_sqlite_db(sys.argv[1], sys.argv[2])
print(json.dumps(result, indent=2))
PY
