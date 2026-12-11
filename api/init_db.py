"""Create or update the database schema.

The single source of truth is supabase_schema.sql at the repository root
(every statement in it is idempotent), so this script just runs that file
against the database configured for the app (SUPABASE_DB_URL or DB_*).

    python init_db.py
"""
from pathlib import Path

from database import get_connection

SCHEMA_FILE = Path(__file__).resolve().parent.parent / "supabase_schema.sql"


def init_db():
    if not SCHEMA_FILE.exists():
        raise SystemExit(f"Schema file not found: {SCHEMA_FILE}")
    print("Connecting to the database...")
    conn = get_connection()
    try:
        conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
        conn.commit()
    finally:
        conn.close()
    print(f"Schema applied from {SCHEMA_FILE.name}.")


if __name__ == "__main__":
    init_db()
