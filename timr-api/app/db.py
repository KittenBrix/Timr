"""SQLite schema + connection management.

Schema follows SPEC.md section 1 exactly, including the `sessions` table
(which replaces the earlier `revoked_tokens` sketch per the "Revised for
clarity" note in section 2) and the partial unique index that backstops
the "at most one active event per user" invariant at the DB level.
"""
import os
import sqlite3

DB_PATH_ENV = "TIMR_DB_PATH"
DEFAULT_DB_PATH = "timr.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    tokens_valid_after INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    name TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    archived_at INTEGER NULL,
    UNIQUE (user_id, name)
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    description TEXT NOT NULL DEFAULT '',
    start_time INTEGER NOT NULL,
    end_time INTEGER NULL,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);

-- DB-level backstop against races: at most one active (end_time IS NULL)
-- event per user. Application code also checks inside the request before
-- inserting/updating, but this index is the source of truth under
-- concurrent writers.
CREATE UNIQUE INDEX IF NOT EXISTS ix_one_active_event
    ON events(user_id) WHERE end_time IS NULL;

CREATE TABLE IF NOT EXISTS sessions (
    jti TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    device_name TEXT NULL,
    created_at INTEGER NOT NULL,
    revoked_at INTEGER NULL
);
"""


def get_db_path() -> str:
    return os.environ.get(DB_PATH_ENV, DEFAULT_DB_PATH)


def get_connection(path: str | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(path or get_db_path(), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    # Required for ON DELETE CASCADE (project delete -> events delete) to
    # actually take effect; SQLite has FK enforcement off by default.
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(path: str | None = None) -> None:
    conn = get_connection(path)
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


def get_db():
    """FastAPI dependency yielding a request-scoped connection."""
    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()
