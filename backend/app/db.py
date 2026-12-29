"""SQLite database management, versioned migrations, online backup & restore."""

from __future__ import annotations

import hashlib
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from app.security import hash_password

MIGRATION_V1_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    full_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'viewer' CHECK (role IN ('admin', 'operator', 'viewer')),
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_sessions_token_hash ON sessions(token_hash);
CREATE INDEX IF NOT EXISTS idx_sessions_expires_at ON sessions(expires_at);

CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    description TEXT NOT NULL DEFAULT '',
    environment TEXT NOT NULL CHECK (environment IN ('development', 'staging', 'production')),
    namespace TEXT NOT NULL DEFAULT 'default',
    current_version TEXT NOT NULL,
    image_ref TEXT NOT NULL,
    repo_url TEXT NOT NULL DEFAULT '',
    health_url TEXT NOT NULL DEFAULT '',
    deployment_status TEXT NOT NULL DEFAULT 'unknown'
        CHECK (deployment_status IN ('healthy', 'degraded', 'deploying', 'failed', 'unknown')),
    health_status TEXT NOT NULL DEFAULT 'unknown'
        CHECK (health_status IN ('healthy', 'degraded', 'down', 'unknown')),
    owner_team TEXT NOT NULL DEFAULT 'platform',
    created_by INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS releases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL,
    version TEXT NOT NULL,
    image_ref TEXT NOT NULL,
    environment TEXT NOT NULL CHECK (environment IN ('development', 'staging', 'production')),
    commit_sha TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'rolling_out', 'deployed', 'failed', 'rolled_back')),
    notes TEXT NOT NULL DEFAULT '',
    created_by INTEGER,
    created_at TEXT NOT NULL,
    FOREIGN KEY (application_id) REFERENCES applications(id) ON DELETE CASCADE,
    FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_releases_app_id ON releases(application_id);

CREATE TABLE IF NOT EXISTS rollback_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL,
    target_release_id INTEGER NOT NULL,
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending_approval'
        CHECK (status IN ('pending_approval', 'approved', 'rejected', 'executed')),
    requested_by INTEGER,
    approved_by INTEGER,
    decision_note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    decided_at TEXT,
    FOREIGN KEY (application_id) REFERENCES applications(id) ON DELETE CASCADE,
    FOREIGN KEY (target_release_id) REFERENCES releases(id) ON DELETE CASCADE,
    FOREIGN KEY (requested_by) REFERENCES users(id) ON DELETE SET NULL,
    FOREIGN KEY (approved_by) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS incidents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('critical', 'high', 'medium', 'low')),
    status TEXT NOT NULL DEFAULT 'open'
        CHECK (status IN ('open', 'investigating', 'mitigated', 'resolved')),
    application_id INTEGER,
    summary TEXT NOT NULL DEFAULT '',
    resolution TEXT NOT NULL DEFAULT '',
    created_by INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    resolved_at TEXT,
    FOREIGN KEY (application_id) REFERENCES applications(id) ON DELETE SET NULL,
    FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_incidents_status ON incidents(status);

CREATE TABLE IF NOT EXISTS incident_notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_id INTEGER NOT NULL,
    body TEXT NOT NULL,
    author_id INTEGER,
    created_at TEXT NOT NULL,
    FOREIGN KEY (incident_id) REFERENCES incidents(id) ON DELETE CASCADE,
    FOREIGN KEY (author_id) REFERENCES users(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_incident_notes_incident_id ON incident_notes(incident_id);
"""

MIGRATION_V2_SQL = """
CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_id INTEGER,
    actor_email TEXT NOT NULL DEFAULT 'system',
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT NOT NULL DEFAULT '',
    result TEXT NOT NULL CHECK (result IN ('success', 'failure', 'denied')),
    details TEXT NOT NULL DEFAULT '{}',
    request_id TEXT NOT NULL DEFAULT '-',
    ip_address TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY (actor_id) REFERENCES users(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_logs_created_at ON audit_logs(created_at);
CREATE INDEX IF NOT EXISTS idx_audit_logs_action ON audit_logs(action);
"""


def _apply_migration_v3(conn: sqlite3.Connection) -> None:
    """Add immutable image digest / revision metadata and GitOps rollback execution tracking."""
    release_cols = {row["name"] for row in conn.execute("PRAGMA table_info(releases)")}
    if "image_digest" not in release_cols:
        conn.execute("ALTER TABLE releases ADD COLUMN image_digest TEXT NOT NULL DEFAULT ''")
    if "deployment_revision" not in release_cols:
        conn.execute("ALTER TABLE releases ADD COLUMN deployment_revision TEXT NOT NULL DEFAULT ''")
    if "approved_by" not in release_cols:
        conn.execute(
            "ALTER TABLE releases ADD COLUMN approved_by INTEGER REFERENCES users(id)"
        )

    rb_cols = {row["name"] for row in conn.execute("PRAGMA table_info(rollback_requests)")}
    additions = [
        ("execution_status", "TEXT NOT NULL DEFAULT 'not_started'"),
        ("external_run_id", "TEXT NOT NULL DEFAULT ''"),
        ("external_run_url", "TEXT NOT NULL DEFAULT ''"),
        ("execution_error", "TEXT NOT NULL DEFAULT ''"),
        ("executed_at", "TEXT"),
        ("idempotency_key", "TEXT NOT NULL DEFAULT ''"),
    ]
    for col_name, col_def in additions:
        if col_name not in rb_cols:
            conn.execute(f"ALTER TABLE rollback_requests ADD COLUMN {col_name} {col_def}")


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _connect(db_path: str, isolation_level: str | None = "") -> sqlite3.Connection:
    path = Path(db_path)
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(
        str(path),
        timeout=10.0,
        check_same_thread=False,
        isolation_level=isolation_level,
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    if str(path) != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
    return conn


@contextmanager
def get_connection(db_path: str) -> Iterator[sqlite3.Connection]:
    conn = _connect(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@contextmanager
def get_immediate_connection(db_path: str) -> Iterator[sqlite3.Connection]:
    """Acquire a write lock immediately (prevents TOCTOU races such as initial admin setup)."""
    conn = _connect(db_path, isolation_level=None)
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def init_db(db_path: str) -> int:
    """Initialize schema and apply versioned migrations idempotently."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                description TEXT NOT NULL,
                applied_at TEXT NOT NULL
            )
            """
        )
        applied = {row["version"] for row in conn.execute("SELECT version FROM schema_migrations")}

        migrations = [
            (1, "core schema (users, sessions, apps, releases, rollbacks, incidents)", None),
            (2, "audit_logs table", MIGRATION_V2_SQL),
            (3, "release digests and rollback execution tracking", None),
        ]

        if 1 not in applied:
            conn.executescript(MIGRATION_V1_SQL)
            conn.execute(
                "INSERT INTO schema_migrations (version, description, applied_at) VALUES (?, ?, ?)",
                (1, migrations[0][1], utc_now_iso()),
            )
        if 2 not in applied:
            conn.executescript(MIGRATION_V2_SQL)
            conn.execute(
                "INSERT INTO schema_migrations (version, description, applied_at) VALUES (?, ?, ?)",
                (2, migrations[1][1], utc_now_iso()),
            )
        if 3 not in applied:
            _apply_migration_v3(conn)
            conn.execute(
                "INSERT INTO schema_migrations (version, description, applied_at) VALUES (?, ?, ?)",
                (3, migrations[2][1], utc_now_iso()),
            )

        row = conn.execute("SELECT MAX(version) AS ver FROM schema_migrations").fetchone()
        return int(row["ver"]) if row and row["ver"] is not None else 0


def get_schema_version(db_path: str) -> int:
    try:
        with get_connection(db_path) as conn:
            row = conn.execute("SELECT MAX(version) AS ver FROM schema_migrations").fetchone()
            return int(row["ver"]) if row and row["ver"] is not None else 0
    except sqlite3.Error:
        return 0


def bootstrap_admin(db_path: str, email: str, full_name: str, password: str) -> bool:
    """Atomically create the initial admin user if configured via env and no users exist yet."""
    if not email or not password:
        return False
    if len(password) < 8:
        raise ValueError("OPSNEXUS_ADMIN_PASSWORD must be at least 8 characters long.")
    with get_immediate_connection(db_path) as conn:
        row = conn.execute("SELECT COUNT(*) AS cnt FROM users").fetchone()
        if row and row["cnt"] > 0:
            return False
        conn.execute(
            """
            INSERT INTO users (email, full_name, password_hash, role, is_active, created_at)
            VALUES (?, ?, ?, 'admin', 1, ?)
            """,
            (email.strip().lower(), full_name.strip(), hash_password(password), utc_now_iso()),
        )
        return True


def purge_expired_sessions(db_path: str) -> int:
    """Remove expired sessions from SQLite and return count deleted."""
    now_iso = utc_now_iso()
    with get_connection(db_path) as conn:
        cursor = conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now_iso,))
        return cursor.rowcount


def check_db_ready(db_path: str) -> bool:
    try:
        with get_connection(db_path) as conn:
            conn.execute("SELECT 1").fetchone()
        return True
    except sqlite3.Error:
        return False


def verify_sqlite_integrity(db_path: str) -> tuple[bool, str]:
    try:
        with get_connection(db_path) as conn:
            row = conn.execute("PRAGMA integrity_check").fetchone()
            result = str(row[0]) if row else "unknown"
            return (result.lower() == "ok"), result
    except sqlite3.Error as exc:
        return False, str(exc)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def backup_sqlite_db(db_path: str, backup_dir: str, retention_count: int = 7) -> dict[str, object]:
    """Create a WAL-safe online SQLite backup with SHA-256 sidecar and integrity check."""
    src_path = Path(db_path)
    if not src_path.is_file():
        raise FileNotFoundError(f"Database file not found: {src_path}")

    dest_dir = Path(backup_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    dest_file = dest_dir / f"opsnexus-{stamp}.db"
    counter = 1
    while dest_file.exists():
        dest_file = dest_dir / f"opsnexus-{stamp}-{counter}.db"
        counter += 1

    src_conn = _connect(str(src_path))
    dest_conn = sqlite3.connect(str(dest_file))
    try:
        src_conn.backup(dest_conn)
    finally:
        dest_conn.close()
        src_conn.close()

    ok, check_msg = verify_sqlite_integrity(str(dest_file))
    if not ok:
        dest_file.unlink(missing_ok=True)
        raise RuntimeError(f"Backup failed integrity check: {check_msg}")

    checksum = _sha256_file(dest_file)
    checksum_file = dest_file.with_suffix(".db.sha256")
    checksum_file.write_text(f"{checksum}  {dest_file.name}\n", encoding="utf-8")

    # Enforce retention policy
    backups = sorted(dest_dir.glob("opsnexus-*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    pruned: list[str] = []
    for old in backups[max(1, retention_count) :]:
        old.unlink(missing_ok=True)
        old.with_suffix(".db.sha256").unlink(missing_ok=True)
        pruned.append(old.name)

    return {
        "backup_file": str(dest_file),
        "sha256": checksum,
        "size_bytes": dest_file.stat().st_size,
        "integrity": check_msg,
        "pruned": pruned,
    }


def restore_sqlite_db(backup_file: str, target_db_path: str) -> dict[str, object]:
    """Verify backup checksum/integrity and restore safely using SQLite's online backup API."""
    src_file = Path(backup_file)
    if not src_file.is_file():
        raise FileNotFoundError(f"Backup file not found: {src_file}")

    checksum_file = src_file.with_suffix(".db.sha256")
    if checksum_file.is_file():
        expected = checksum_file.read_text(encoding="utf-8").strip().split()[0]
        actual = _sha256_file(src_file)
        if expected != actual:
            raise ValueError("Backup checksum mismatch — refusing to restore corrupted file.")

    ok, check_msg = verify_sqlite_integrity(str(src_file))
    if not ok:
        raise ValueError(f"Backup failed integrity check: {check_msg}")

    target_path = Path(target_db_path)
    target_path.parent.mkdir(parents=True, exist_ok=True)

    src_conn = sqlite3.connect(str(src_file))
    dest_conn = sqlite3.connect(str(target_path))
    try:
        src_conn.backup(dest_conn)
    finally:
        dest_conn.close()
        src_conn.close()

    ok_after, after_msg = verify_sqlite_integrity(str(target_path))
    if not ok_after:
        raise RuntimeError(f"Restored database failed integrity check: {after_msg}")

    return {"restored_to": str(target_path), "integrity": after_msg}
