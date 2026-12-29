"""SQLite migration, online backup, checksum, restore, and session cleanup tests."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.db import (
    MIGRATION_V1_SQL,
    backup_sqlite_db,
    get_connection,
    init_db,
    purge_expired_sessions,
    restore_sqlite_db,
    verify_sqlite_integrity,
)


def test_v1_to_v3_migration_preserves_existing_data(tmp_path: Path) -> None:
    db_file = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(db_file))
    try:
        conn.executescript(MIGRATION_V1_SQL)
        conn.execute(
            """
            INSERT INTO users (email, full_name, password_hash, role, is_active, created_at)
            VALUES (
                'legacy@opsnexus.local', 'Legacy User', 'hash', 'admin', 1, '2026-01-01T00:00:00Z'
            )
            """
        )
        conn.execute(
            """
            INSERT INTO applications (
                name, environment, namespace, current_version, image_ref, created_at, updated_at
            ) VALUES (
                'legacy-app', 'staging', 'staging', '1.0.0', 'docker.io/vensid007/legacy:1.0.0',
                '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z'
            )
            """
        )
        conn.commit()
    finally:
        conn.close()

    version = init_db(str(db_file))
    assert version >= 3

    with get_connection(str(db_file)) as conn:
        user = conn.execute("SELECT email FROM users").fetchone()
        assert user["email"] == "legacy@opsnexus.local"
        app = conn.execute("SELECT name FROM applications").fetchone()
        assert app["name"] == "legacy-app"
        # Verify v2 audit_logs and v3 columns exist
        audit_cols = {r["name"] for r in conn.execute("PRAGMA table_info(audit_logs)")}
        assert "request_id" in audit_cols
        rel_cols = {r["name"] for r in conn.execute("PRAGMA table_info(releases)")}
        assert "image_digest" in rel_cols
        rb_cols = {r["name"] for r in conn.execute("PRAGMA table_info(rollback_requests)")}
        assert "execution_status" in rb_cols


def test_online_backup_retention_checksum_and_restore(tmp_path: Path) -> None:
    db_file = tmp_path / "opsnexus.db"
    backup_dir = tmp_path / "backups"
    init_db(str(db_file))

    with get_connection(str(db_file)) as conn:
        conn.execute(
            """
            INSERT INTO applications (
                name, environment, namespace, current_version, image_ref, created_at, updated_at
            ) VALUES (
                'backup-app', 'production', 'prod', '2.0.0', 'docker.io/vensid007/backup:2.0.0',
                '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z'
            )
            """
        )

    b1 = backup_sqlite_db(str(db_file), str(backup_dir), retention_count=2)
    b2 = backup_sqlite_db(str(db_file), str(backup_dir), retention_count=2)
    b3 = backup_sqlite_db(str(db_file), str(backup_dir), retention_count=2)
    assert Path(str(b3["backup_file"])).is_file()
    assert len(list(backup_dir.glob("opsnexus-*.db"))) == 2
    assert b1["integrity"] == "ok"
    assert b2["sha256"]

    # Corrupt checksum test
    checksum_path = Path(str(b3["backup_file"])).with_suffix(".db.sha256")
    orig_checksum = checksum_path.read_text(encoding="utf-8")
    checksum_path.write_text("0" * 64 + "  tampered.db\n", encoding="utf-8")
    with pytest.raises(ValueError, match="checksum mismatch"):
        restore_sqlite_db(str(b3["backup_file"]), str(tmp_path / "bad_restore.db"))

    # Restore valid backup
    checksum_path.write_text(orig_checksum, encoding="utf-8")
    target = tmp_path / "restored.db"
    result = restore_sqlite_db(str(b3["backup_file"]), str(target))
    assert result["integrity"] == "ok"
    ok, _ = verify_sqlite_integrity(str(target))
    assert ok is True
    with get_connection(str(target)) as conn:
        row = conn.execute("SELECT name, current_version FROM applications").fetchone()
        assert row["name"] == "backup-app"
        assert row["current_version"] == "2.0.0"


def test_purge_expired_sessions(tmp_path: Path) -> None:
    db_file = tmp_path / "sessions.db"
    init_db(str(db_file))
    past = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    future = (datetime.now(UTC) + timedelta(hours=2)).isoformat()
    now = datetime.now(UTC).isoformat()

    with get_connection(str(db_file)) as conn:
        conn.execute(
            """
            INSERT INTO users (email, full_name, password_hash, role, is_active, created_at)
            VALUES ('u@opsnexus.local', 'User', 'h', 'viewer', 1, ?)
            """,
            (now,),
        )
        uid = conn.execute("SELECT id FROM users").fetchone()["id"]
        conn.execute(
            "INSERT INTO sessions (user_id, token_hash, created_at, expires_at) "
            "VALUES (?, ?, ?, ?)",
            (uid, "expired-hash", now, past),
        )
        conn.execute(
            "INSERT INTO sessions (user_id, token_hash, created_at, expires_at) "
            "VALUES (?, ?, ?, ?)",
            (uid, "active-hash", now, future),
        )

    deleted = purge_expired_sessions(str(db_file))
    assert deleted == 1
    with get_connection(str(db_file)) as conn:
        remaining = conn.execute("SELECT token_hash FROM sessions").fetchall()
        assert [r["token_hash"] for r in remaining] == ["active-hash"]
