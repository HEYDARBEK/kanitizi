"""SQLite kalıcılık — org bazlı veri ayrımı sorgu seviyesinde zorunlu.

Her erişim org_id ile scoped sorgu üzerinden yapılır; hazır sözlük döner.
Bağlantılar iş-parçacığı-yereldir (WAL + foreign_keys açık).
"""

from __future__ import annotations

import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS organizations(
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  brand TEXT NOT NULL DEFAULT '',
  plan TEXT NOT NULL DEFAULT 'pilot',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS users(
  id TEXT PRIMARY KEY,
  org_id TEXT NOT NULL REFERENCES organizations(id),
  email TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'owner',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions(
  token TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id),
  expires_at REAL NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS projects(
  id TEXT PRIMARY KEY,
  org_id TEXT NOT NULL REFERENCES organizations(id),
  name TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  preset TEXT NOT NULL DEFAULT 'generic',
  created_by TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS packages(
  id TEXT PRIMARY KEY,
  org_id TEXT NOT NULL,
  project_id TEXT NOT NULL REFERENCES projects(id),
  display_name TEXT NOT NULL,
  storage_path TEXT NOT NULL,
  file_count INTEGER NOT NULL DEFAULT 0,
  size_bytes INTEGER NOT NULL DEFAULT 0,
  uploaded_by TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs(
  id TEXT PRIMARY KEY,
  org_id TEXT NOT NULL,
  project_id TEXT NOT NULL REFERENCES projects(id),
  package_id TEXT NOT NULL REFERENCES packages(id),
  engine_run_id TEXT,
  status TEXT NOT NULL DEFAULT 'queued',
  preset TEXT NOT NULL DEFAULT 'generic',
  compare_to TEXT NOT NULL DEFAULT '',
  brand TEXT NOT NULL DEFAULT '',
  verdict TEXT,
  findings_total INTEGER,
  findings_by_priority TEXT NOT NULL DEFAULT '{}',
  error TEXT,
  queued_at TEXT,
  started_at TEXT,
  finished_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_projects_org ON projects(org_id);
CREATE INDEX IF NOT EXISTS idx_packages_project ON packages(project_id);
CREATE INDEX IF NOT EXISTS idx_runs_project ON runs(project_id);
CREATE INDEX IF NOT EXISTS idx_runs_package ON runs(package_id);
CREATE TABLE IF NOT EXISTS invitations(
  id TEXT PRIMARY KEY,
  org_id TEXT NOT NULL REFERENCES organizations(id),
  email TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'member',
  token_hash TEXT NOT NULL UNIQUE,
  created_by TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  expires_at REAL NOT NULL,
  accepted_at TEXT
);
CREATE TABLE IF NOT EXISTS password_resets(
  token_hash TEXT PRIMARY KEY,
  user_id TEXT NOT NULL REFERENCES users(id),
  created_at TEXT NOT NULL,
  expires_at REAL NOT NULL,
  used_at TEXT
);
CREATE TABLE IF NOT EXISTS audit_log(
  id TEXT PRIMARY KEY,
  ts TEXT NOT NULL,
  org_id TEXT,
  user_id TEXT,
  action TEXT NOT NULL,
  target_type TEXT NOT NULL DEFAULT '',
  target_id TEXT NOT NULL DEFAULT '',
  detail TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_audit_org ON audit_log(org_id, ts);
CREATE INDEX IF NOT EXISTS idx_invitations_org ON invitations(org_id);
"""


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id() -> str:
    return uuid.uuid4().hex[:12]


class Database:
    """Thread-safe SQLite sarmalayıcı (thread-local bağlantılar)."""

    def __init__(self, path: str | Path):
        self.path = str(path)
        self._local = threading.local()
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.conn() as c:
            c.executescript(SCHEMA)

    def conn(self) -> sqlite3.Connection:
        c = getattr(self._local, "conn", None)
        if c is None:
            c = sqlite3.connect(self.path, timeout=30)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA foreign_keys = ON")
            c.execute("PRAGMA journal_mode = WAL")
            self._local.conn = c
        return c

    def close(self) -> None:
        """Bu iş parçacığındaki bağlantıyı kapatır (Windows dosya kilidi:
        TemporaryDirectory/restore silmeden önce kapatılmalı)."""
        c = getattr(self._local, "conn", None)
        if c is not None:
            c.close()
            self._local.conn = None

    def execute(self, sql: str, params: tuple = ()) -> None:
        with self.conn() as c:
            c.execute(sql, params)

    def query(self, sql: str, params: tuple = ()) -> list[dict]:
        with self.conn() as c:
            return [dict(r) for r in c.execute(sql, params).fetchall()]

    def one(self, sql: str, params: tuple = ()) -> dict | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    # --- org-scoped erişimler ---------------------------------------
    def org_project(self, org_id: str, project_id: str) -> dict | None:
        return self.one(
            "SELECT * FROM projects WHERE id=? AND org_id=?",
            (project_id, org_id))

    def org_projects(self, org_id: str) -> list[dict]:
        return self.query(
            "SELECT * FROM projects WHERE org_id=? ORDER BY created_at DESC",
            (org_id,))

    def project_packages(self, org_id: str, project_id: str) -> list[dict]:
        return self.query(
            "SELECT * FROM packages WHERE project_id=? AND org_id=? "
            "ORDER BY created_at DESC", (project_id, org_id))

    def get_package(self, org_id: str, package_id: str) -> dict | None:
        return self.one(
            "SELECT * FROM packages WHERE id=? AND org_id=?",
            (package_id, org_id))

    def project_runs(self, org_id: str, project_id: str) -> list[dict]:
        return self.query(
            "SELECT r.*, p.display_name AS package_name FROM runs r "
            "JOIN packages p ON p.id = r.package_id "
            "WHERE r.project_id=? AND r.org_id=? "
            "ORDER BY r.queued_at DESC", (project_id, org_id))

    def get_run(self, org_id: str, run_id: str) -> dict | None:
        return self.one(
            "SELECT r.*, p.display_name AS package_name, "
            "p.storage_path AS package_path, pr.name AS project_name "
            "FROM runs r JOIN packages p ON p.id = r.package_id "
            "JOIN projects pr ON pr.id = r.project_id "
            "WHERE r.id=? AND r.org_id=?", (run_id, org_id))
