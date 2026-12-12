"""SQLite storage for chat sessions and messages."""
import json
import sqlite3
import time
from contextlib import contextmanager
from typing import Any, Dict, List, Optional

from config import DB_PATH


@contextmanager
def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        with conn:  # commit, or roll back on error
            yield conn
    finally:
        conn.close()


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                doc_name TEXT NOT NULL,
                model_name TEXT NOT NULL,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                context_json TEXT,
                is_fallback INTEGER DEFAULT 0,
                timestamp REAL NOT NULL,
                FOREIGN KEY (session_id) REFERENCES sessions (id) ON DELETE CASCADE
            )
        """)
        # Older databases identify the document by name only.
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(sessions)")}
        if "doc_path" not in columns:
            conn.execute("ALTER TABLE sessions ADD COLUMN doc_path TEXT")


def create_session(
    session_id: str, title: str, doc_name: str, model_name: str, doc_path: Optional[str] = None
) -> Dict[str, Any]:
    now = time.time()
    with _connect() as conn:
        conn.execute(
            "INSERT INTO sessions (id, title, doc_name, model_name, created_at, updated_at, doc_path)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (session_id, title, doc_name, model_name, now, now, doc_path),
        )
    return get_session(session_id)


def update_session_model(session_id: str, model_name: str) -> None:
    with _connect() as conn:
        conn.execute("UPDATE sessions SET model_name = ? WHERE id = ?", (model_name, session_id))


def update_session_title(session_id: str, title: str) -> None:
    with _connect() as conn:
        conn.execute("UPDATE sessions SET title = ? WHERE id = ?", (title, session_id))


def list_sessions() -> List[Dict[str, Any]]:
    with _connect() as conn:
        return [dict(row) for row in conn.execute("SELECT * FROM sessions ORDER BY updated_at DESC")]


def get_session(session_id: str) -> Optional[Dict[str, Any]]:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        return dict(row) if row else None


def delete_session(session_id: str) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
        conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))


def add_message(
    session_id: str, role: str, content: str, context: Optional[List[Dict[str, Any]]] = None, is_fallback: bool = False
) -> None:
    now = time.time()
    context_json = json.dumps(context, ensure_ascii=False) if context else None
    with _connect() as conn:
        conn.execute(
            "INSERT INTO messages (session_id, role, content, context_json, is_fallback, timestamp)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (session_id, role, content, context_json, int(is_fallback), now),
        )
        conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (now, session_id))


def get_messages(session_id: str) -> List[Dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute("SELECT * FROM messages WHERE session_id = ? ORDER BY id", (session_id,)).fetchall()
    messages = []
    for row in rows:
        message = dict(row)
        context_json = message.pop("context_json")
        message["context"] = json.loads(context_json) if context_json else None
        messages.append(message)
    return messages


init_db()
