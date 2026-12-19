import json
import logging
import os
import sqlite3
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

DB_PATH = os.getenv("LEAD_STATE_DB", "lead_state.db")

STAGES = ("new", "brief_complete", "proposal_sent", "accepted", "pdf_sent")
PROPOSAL_SENT = "proposal_sent"


def _connect() -> sqlite3.Connection:
    parent = os.path.dirname(os.path.abspath(DB_PATH))
    if parent and not os.path.exists(parent):
        os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db() -> None:
    """Create the leads table if missing. Safe to call on every import."""
    conn = _connect()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS leads (
            phone TEXT PRIMARY KEY,
            brief TEXT,
            proposal_text TEXT,
            stage TEXT NOT NULL DEFAULT 'new',
            quote_amount TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def count_leads() -> int:
    conn = _connect()
    try:
        return conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
    finally:
        conn.close()


def get_lead(phone: str) -> dict | None:
    """Return lead row for phone, or None if never seen."""
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM leads WHERE phone=?", (phone,)).fetchone()
    finally:
        conn.close()
    if row is None:
        return None
    return dict(row)


def upsert_lead(phone: str, **fields) -> dict:
    """Insert or update a lead. Returns the full row."""
    now = _now()
    fields.setdefault("created_at", now)
    fields["updated_at"] = now
    conn = _connect()
    try:
        existing = conn.execute("SELECT 1 FROM leads WHERE phone=?", (phone,)).fetchone()
        if existing:
            set_clause = ", ".join(f"{k}=?" for k in fields)
            conn.execute(
                f"UPDATE leads SET {set_clause} WHERE phone=?",
                [*fields.values(), phone],
            )
        else:
            cols = ", ".join(["phone"] + list(fields.keys()))
            placeholders = ", ".join(["?"] * (1 + len(fields)))
            conn.execute(
                f"INSERT INTO leads ({cols}) VALUES ({placeholders})",
                [phone, *fields.values()],
            )
        conn.commit()
        row = conn.execute("SELECT * FROM leads WHERE phone=?", (phone,)).fetchone()
    finally:
        conn.close()
    return dict(row)


def set_stage(phone: str, stage: str) -> dict:
    """Transition a lead to a new stage, logging the transition."""
    if stage not in STAGES:
        raise ValueError(f"Unknown stage: {stage}")
    lead = get_lead(phone)
    prior = lead["stage"] if lead else "none"
    logger.info(f"State phone={_mask_phone(phone)} stage={stage} (was {prior})")
    if lead:
        return upsert_lead(phone, stage=stage)
    return upsert_lead(phone, brief=None, proposal_text=None, stage=stage, quote_amount=None)


def _mask_phone(phone: str) -> str:
    if not phone:
        return "****"
    if len(phone) <= 4:
        return "*" * len(phone)
    return "*" * (len(phone) - 4) + phone[-4:]


# Create table on import so state survives across app restarts (file-backed SQLite).
init_db()
