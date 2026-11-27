"""Camada de persistência: conexão SQLite e repositórios."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS acceptances (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    policy_version TEXT NOT NULL,
    accepted_at TEXT NOT NULL,
    PRIMARY KEY (user_id, policy_version)
);
"""

DEFAULT_SETTINGS = {
    "enabled": "1",
    "version": "1.0",
    "title": "Atualizamos nossa Política de Privacidade",
    "content": (
        "Atualizamos nossa Política de Privacidade para explicar melhor como "
        "coletamos e usamos seus dados.\n\nAo clicar em \"Li e aceito\", você "
        "confirma que leu e concorda com a versão vigente dos termos."
    ),
}

SEED_USERS = [
    ("Ana Souza", "ana@example.com"),
    ("Bruno Lima", "bruno@example.com"),
    ("Carla Mendes", "carla@example.com"),
]


class Database:
    def __init__(self, path: str):
        self.path = path

    @contextmanager
    def connection(self):
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init(self, seed: bool = True) -> None:
        with self.connection() as conn:
            conn.executescript(SCHEMA)
            conn.executemany(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                DEFAULT_SETTINGS.items(),
            )
            if seed and conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
                conn.executemany("INSERT INTO users (name, email) VALUES (?, ?)", SEED_USERS)


class UserRepository:
    def __init__(self, db: Database):
        self.db = db

    def all(self) -> list[dict]:
        with self.db.connection() as conn:
            rows = conn.execute("SELECT id, name, email FROM users ORDER BY id").fetchall()
        return [dict(r) for r in rows]

    def exists(self, user_id: int) -> bool:
        with self.db.connection() as conn:
            return conn.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone() is not None


class SettingsRepository:
    def __init__(self, db: Database):
        self.db = db

    def get_all(self) -> dict[str, str]:
        with self.db.connection() as conn:
            return {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM settings")}

    def set_many(self, values: dict[str, str]) -> None:
        with self.db.connection() as conn:
            conn.executemany(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                values.items(),
            )


class AcceptanceRepository:
    def __init__(self, db: Database):
        self.db = db

    def has(self, user_id: int, version: str) -> bool:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT 1 FROM acceptances WHERE user_id = ? AND policy_version = ?",
                (user_id, version),
            ).fetchone()
        return row is not None

    def add(self, user_id: int, version: str) -> None:
        """Idempotente: o aceite original é mantido se já existir."""
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self.db.connection() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO acceptances (user_id, policy_version, accepted_at) "
                "VALUES (?, ?, ?)",
                (user_id, version, now),
            )

    def accepted_map(self, version: str) -> dict[int, str]:
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT user_id, accepted_at FROM acceptances WHERE policy_version = ?",
                (version,),
            ).fetchall()
        return {r["user_id"]: r["accepted_at"] for r in rows}
