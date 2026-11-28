"""SQLite storage. Only masked text is ever written here."""
import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone

from app.services.settings import BACKEND_DIR, directory

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    seq             INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id       TEXT UNIQUE NOT NULL,
    user_id         TEXT NOT NULL,
    category        TEXT NOT NULL,
    priority        TEXT NOT NULL,
    summary         TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'Open',
    idempotency_key TEXT UNIQUE,
    created_at      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS conversations (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at     TEXT NOT NULL,
    user_id        TEXT NOT NULL,
    masked_message TEXT NOT NULL,
    reply          TEXT NOT NULL,
    outcome        TEXT NOT NULL,
    category       TEXT NOT NULL,
    priority       TEXT NOT NULL,
    article_id     TEXT,
    ticket_id      TEXT,
    reason         TEXT NOT NULL,
    details_json   TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS audit_log (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    at              TEXT NOT NULL,
    conversation_id INTEGER NOT NULL,
    actor           TEXT NOT NULL,
    action          TEXT NOT NULL,
    field           TEXT,
    old_value       TEXT,
    new_value       TEXT,
    reason          TEXT NOT NULL
);
"""


def db_path() -> str:
    # Read on every call so tests can point HELPDESK_DB at a temp file.
    return os.getenv("HELPDESK_DB", str(BACKEND_DIR / "helpdesk.db"))


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(db_path(), timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def init_db() -> None:
    """Create tables and seed the mock open tickets from directory.json."""
    with connect() as conn:
        conn.executescript(SCHEMA)
        for t in directory().get("open_tickets", []):
            created = datetime.now(timezone.utc) - timedelta(days=t.get("days_ago", 0))
            conn.execute(
                "INSERT OR IGNORE INTO tickets (seq, ticket_id, user_id, category, priority, "
                "summary, status, idempotency_key, created_at) VALUES (?,?,?,?,?,?, 'Open', ?, ?)",
                (int(t["ticket_id"].split("-")[1]), t["ticket_id"], t["user_id"], t["category"],
                 t["priority"], t["summary"], f"seed:{t['ticket_id']}",
                 created.isoformat(timespec="seconds")),
            )


def save_conversation(record: dict) -> int:
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO conversations (created_at, user_id, masked_message, reply, outcome, "
            "category, priority, article_id, ticket_id, reason, details_json) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (now_iso(), record["user_id"], record["masked_message"], record["reply"],
             record["outcome"], record["category"], record["priority"], record.get("article_id"),
             record.get("ticket_id"), record["reason"], json.dumps(record.get("details", {}))),
        )
        conn.execute(
            "INSERT INTO audit_log (at, conversation_id, actor, action, new_value, reason) "
            "VALUES (?,?, 'assistant', 'decision', ?, ?)",
            (now_iso(), cur.lastrowid, record["outcome"], record["reason"]),
        )
        return cur.lastrowid


def get_conversation(conversation_id: int) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM conversations WHERE id=?", (conversation_id,)).fetchone()
    return _row_to_dict(row) if row else None


OVERRIDABLE_FIELDS = ("category", "priority", "outcome")


def override(conversation_id: int, actor: str, field: str, new_value: str, reason: str) -> dict:
    """Change one field and record old value, new value and reason in the audit log."""
    if field not in OVERRIDABLE_FIELDS:  # whitelist: field name goes into SQL below
        raise ValueError("Field cannot be overridden.")
    with connect() as conn:
        row = conn.execute(f"SELECT {field} FROM conversations WHERE id=?",
                           (conversation_id,)).fetchone()
        if row is None:
            raise LookupError("Conversation not found.")
        conn.execute(f"UPDATE conversations SET {field}=? WHERE id=?", (new_value, conversation_id))
        conn.execute(
            "INSERT INTO audit_log (at, conversation_id, actor, action, field, old_value, "
            "new_value, reason) VALUES (?,?,?, 'override', ?,?,?,?)",
            (now_iso(), conversation_id, actor, field, row[field], new_value, reason),
        )
    return get_conversation(conversation_id)


def list_audit() -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM audit_log ORDER BY id DESC").fetchall()
    return [dict(r) for r in rows]


def _row_to_dict(row: sqlite3.Row) -> dict:
    d = dict(row)
    if "details_json" in d:
        d["details"] = json.loads(d.pop("details_json") or "{}")
    return d


def list_conversations() -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM conversations ORDER BY id DESC").fetchall()
    return [_row_to_dict(r) for r in rows]


def list_tickets() -> list[dict]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM tickets ORDER BY seq DESC").fetchall()
    return [dict(r) for r in rows]
