# SQLite Database Reliability, Backup & Restore

OpsNexus uses **SQLite in WAL mode** for single-node portability and zero external DB overhead.
Always run **exactly 1 backend replica** (writer) while using SQLite.

## Versioned Schema Migrations
Implemented in `backend/app/db.py` (`init_db()` runs automatically on startup):
- **v1**: Core tables (`users`, `sessions`, `applications`, `releases`, `rollback_requests`, `incidents`, `incident_notes`).
- **v2**: `audit_logs` table with indexes on `action`, `created_at`, `request_id`.
- **v3**: Immutable metadata columns on `releases` (`image_digest`, `deployment_revision`, `approved_by`) and execution tracking columns on `rollback_requests` (`execution_status`, `external_run_url`, `execution_error`, `execution_note`, `idempotency_key`, `executed_at`).

Existing data is preserved across upgrades. Verified by `backend/tests/test_db_reliability.py` (`test_v1_to_v3_migration_preserves_existing_data`).

## Safe Online Backup (WAL-Aware)
Never copy an active WAL database using raw `cp`. Use the SQLite online backup API:

```bash
chmod +x scripts/backup-sqlite.sh scripts/restore-sqlite.sh
OPSNEXUS_DB_PATH=./data/opsnexus.db \
OPSNEXUS_BACKUP_DIR=./data/backups \
OPSNEXUS_BACKUP_RETENTION_COUNT=7 \
./scripts/backup-sqlite.sh
```

Each backup creates:
- `opsnexus-<UTCSTAMP>.db`
- `opsnexus-<UTCSTAMP>.db.sha256`
And runs `PRAGMA integrity_check` before pruning backups older than `OPSNEXUS_BACKUP_RETENTION_COUNT`.

## Restore Procedure
1. Stop the OpsNexus backend container/pod so no writer is active.
2. Verify and restore:
```bash
./scripts/restore-sqlite.sh ./data/backups/opsnexus-<UTCSTAMP>.db ./data/opsnexus.db
```
3. Restart the backend and confirm `/health/ready` returns `{"database": "ok"}`.

## Migration Rollback / Recovery
If a future schema upgrade causes issues:
1. Stop the backend.
2. Restore the pre-upgrade `.db` backup created via `scripts/backup-sqlite.sh`.
3. Roll back the backend image tag to the matching previous immutable tag (`sha-<7>`).
4. Start the backend and verify `/health/ready` and `opsnexus_database_schema_version`.

## Verification Status
- Fresh initialization, v1→v3 migration, online backup, SHA-256 tamper rejection, retention pruning, restore, and expired session purge: **TESTED LOCALLY** (`backend/tests/test_db_reliability.py`).
- Automated Kubernetes CronJob backup on K3s: **NOT VERIFIED** (run `scripts/backup-sqlite.sh` manually or via host cron).
