"""Mock ticket system plus a safe client around it.

MockTicketAPI.create_ticket(user, category, priority, summary, idempotency_key)
behaves like a remote API: it can time out AFTER the ticket was saved, so the
caller cannot know whether the ticket exists. The idempotency key makes a retry
return the same ticket instead of creating a second one.
"""
import hashlib
import os
import sqlite3
import uuid
from datetime import datetime, timezone

from app.db.database import connect, now_iso


class TicketTimeout(Exception):
    pass


def _find_by_key(key: str) -> str | None:
    with connect() as conn:
        row = conn.execute("SELECT ticket_id FROM tickets WHERE idempotency_key=?", (key,)).fetchone()
    return row["ticket_id"] if row else None


class MockTicketAPI:
    def __init__(self):
        # How many upcoming create calls should time out after saving.
        # Set by test/eval setup, or MOCK_TICKET_TIMEOUTS=1 for a live demo.
        self.timeouts_remaining = int(os.getenv("MOCK_TICKET_TIMEOUTS", "0"))

    def create_ticket(self, user_id, category, priority, summary, idempotency_key) -> str:
        existing = _find_by_key(idempotency_key)
        if existing:
            return existing  # same request seen before: return the same ticket
        try:
            with connect() as conn:
                cur = conn.execute(
                    "INSERT INTO tickets (ticket_id, user_id, category, priority, summary, "
                    "idempotency_key, created_at) VALUES (?,?,?,?,?,?,?)",
                    (f"pending-{uuid.uuid4()}", user_id, category, priority, summary[:500],
                     idempotency_key, now_iso()),
                )
                ticket_id = f"INC-{cur.lastrowid}"
                conn.execute("UPDATE tickets SET ticket_id=? WHERE seq=?", (ticket_id, cur.lastrowid))
        except sqlite3.IntegrityError:
            return _find_by_key(idempotency_key)  # a parallel call created it first
        if self.timeouts_remaining > 0:
            self.timeouts_remaining -= 1
            raise TicketTimeout("ticket API timed out")  # ticket WAS created
        return ticket_id


MOCK_API = MockTicketAPI()


def idempotency_key(user_id: str, category: str, summary: str) -> str:
    day = datetime.now(timezone.utc).date().isoformat()
    raw = f"{user_id}|{category}|{' '.join(summary.lower().split())}|{day}"
    return hashlib.sha256(raw.encode()).hexdigest()


def create_ticket_safely(user_id, category, priority, summary, attempts: int = 3):
    """Returns (ticket_id or None, log). None means we could NOT confirm a ticket."""
    key = idempotency_key(user_id, category, summary)
    log = []
    for attempt in range(1, attempts + 1):
        try:
            ticket_id = MOCK_API.create_ticket(user_id, category, priority, summary, key)
            log.append(f"attempt {attempt}: confirmed {ticket_id}")
            return ticket_id, log
        except TicketTimeout:
            log.append(f"attempt {attempt}: timed out, retrying with the same idempotency key")
    ticket_id = _find_by_key(key)  # final check: did one of the timed-out calls succeed?
    log.append(f"final lookup: {ticket_id or 'not found'}")
    return ticket_id, log


def find_open_duplicate(user_id: str, category: str) -> dict | None:
    """An open ticket for the same user and category counts as the same issue."""
    with connect() as conn:
        row = conn.execute(
            "SELECT ticket_id, summary, created_at FROM tickets "
            "WHERE user_id=? AND category=? AND status='Open' ORDER BY seq LIMIT 1",
            (user_id, category),
        ).fetchone()
    return dict(row) if row else None


def open_tickets_for(user_id: str) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT ticket_id, category, priority, summary, created_at FROM tickets "
            "WHERE user_id=? AND status='Open' ORDER BY seq", (user_id,),
        ).fetchall()
    return [dict(r) for r in rows]
