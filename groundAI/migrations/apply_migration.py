#!/usr/bin/env python3
"""Apply Ground AI migrations to aibriefing.db."""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent.parent.parent / "aibriefing.db"
MIGRATION_DIR = Path(__file__).parent


def already_applied(conn: sqlite3.Connection, version: str) -> bool:
    try:
        row = conn.execute(
            "SELECT 1 FROM schema_migrations WHERE version = ?", (version,)
        ).fetchone()
        return row is not None
    except sqlite3.OperationalError:
        return False


def _ensure_schema_migrations(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)


def _apply_file(conn: sqlite3.Connection, sql_path: Path) -> None:
    version = sql_path.stem
    if already_applied(conn, version):
        print(f"Migration {version} already applied. Skipping.")
        return

    sql = sql_path.read_text(encoding="utf-8")
    conn.executescript(sql)
    conn.execute(
        "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
        (version,),
    )
    conn.commit()
    print(f"Migration {version} applied successfully.")


def apply():
    if not DB_PATH.exists():
        raise FileNotFoundError(f"DB not found: {DB_PATH}")

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    _ensure_schema_migrations(conn)

    try:
        for sql_path in sorted(MIGRATION_DIR.glob("[0-9][0-9][0-9]_*.sql")):
            _apply_file(conn, sql_path)
    finally:
        conn.close()


if __name__ == "__main__":
    apply()
