import logging
import os
import sqlite3
from datetime import datetime, timezone
from urllib.parse import urlparse

import psycopg2

logger = logging.getLogger(__name__)

DB_PATH = os.getenv("LEAD_STATE_DB", "lead_state.db")
DATABASE_URL = os.getenv("DATABASE_URL", "")

STAGES = ("new", "brief_complete", "proposal_sent", "accepted", "pdf_sent")
PROPOSAL_SENT = "proposal_sent"

_ACTIVE_BACKEND = "sqlite"
_ACTIVE_HOST = None


def _mask_host(url: str) -> str:
    try:
        return urlparse(url).hostname or "unknown"
    except Exception:
        return "unknown"


def _mark_backend(backend: str, host: str | None = None) -> None:
    global _ACTIVE_BACKEND, _ACTIVE_HOST
    _ACTIVE_BACKEND = backend
    _ACTIVE_HOST = host


def get_backend_info() -> tuple[str, str | None]:
    return _ACTIVE_BACKEND, _ACTIVE_HOST


def _determine_backend() -> bool:
    """Decide the active backend at startup and log it loudly.

    Returns True if Postgres, False if falling back to SQLite.
    """
    if DATABASE_URL:
        try:
            conn = psycopg2.connect(DATABASE_URL)
            conn.cursor().execute("SELECT 1")
            conn.commit()
            conn.close()
            _mark_backend("postgres", _mask_host(DATABASE_URL))
            logger.info(f"Using Postgres (host={_ACTIVE_HOST})")
            return True
        except Exception as e:
            logger.warning(f"FALLBACK TO SQLITE - Postgres failed: {e}")
    _mark_backend("sqlite")
    logger.info(f"Using SQLite ({DB_PATH})")
    return False


def _connect():
    if DATABASE_URL:
        try:
            conn = psycopg2.connect(DATABASE_URL)
            conn.cursor().execute("SELECT 1")
            conn.commit()
            _mark_backend("postgres", _mask_host(DATABASE_URL))
            return conn
        except Exception as e:
            logger.warning(f"FALLBACK TO SQLITE - Postgres failed: {e}")
    parent = os.path.dirname(os.path.abspath(DB_PATH))
    if parent and not os.path.exists(parent):
        os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    _mark_backend("sqlite")
    return conn


def _adapt(conn, sql: str) -> str:
    """Convert SQLite ? placeholders to Postgres %s placeholders."""
    if isinstance(conn, psycopg2.extensions.connection):
        return sql.replace("?", "%s")
    return sql


def _exec(conn, sql: str, params=()):
    cur = conn.cursor()
    cur.execute(_adapt(conn, sql), params)
    return cur


def _row_dict(cur, row):
    if row is None:
        return None
    if hasattr(row, "keys"):
        return dict(row)
    cols = [d[0] for d in cur.description]
    return dict(zip(cols, row))


def init_db() -> None:
    """Create the leads and processed_wamids tables if missing. Safe to call on every import."""
    conn = _connect()
    try:
        _exec(
            conn,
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
            """,
        )
        _exec(
            conn,
            """
            CREATE TABLE IF NOT EXISTS processed_wamids (
                wamid TEXT PRIMARY KEY,
                processed_at TEXT NOT NULL
            )
            """,
        )
        conn.commit()
    finally:
        conn.close()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def count_leads() -> int:
    conn = _connect()
    try:
        return _exec(conn, "SELECT COUNT(*) FROM leads").fetchone()[0]
    finally:
        conn.close()


def get_lead(phone: str) -> dict | None:
    """Return lead row for phone, or None if never seen."""
    conn = _connect()
    try:
        cur = _exec(conn, "SELECT * FROM leads WHERE phone=?", (phone,))
        row = cur.fetchone()
        return _row_dict(cur, row)
    finally:
        conn.close()


def upsert_lead(phone: str, **fields) -> dict:
    """Insert or update a lead. Returns the full row."""
    now = _now()
    fields.setdefault("created_at", now)
    fields["updated_at"] = now
    conn = _connect()
    try:
        existing = _exec(conn, "SELECT 1 FROM leads WHERE phone=?", (phone,)).fetchone()
        if existing:
            set_clause = ", ".join(f"{k}=?" for k in fields)
            _exec(
                conn,
                f"UPDATE leads SET {set_clause} WHERE phone=?",
                [*fields.values(), phone],
            )
        else:
            cols = ", ".join(["phone"] + list(fields.keys()))
            placeholders = ", ".join(["?"] * (1 + len(fields)))
            _exec(
                conn,
                f"INSERT INTO leads ({cols}) VALUES ({placeholders})",
                [phone, *fields.values()],
            )
        conn.commit()
        cur = _exec(conn, "SELECT * FROM leads WHERE phone=?", (phone,))
        row = cur.fetchone()
        return _row_dict(cur, row)
    finally:
        conn.close()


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


def is_wamid_processed(wamid: str) -> bool:
    """Return True if this WhatsApp message ID was already processed."""
    conn = _connect()
    try:
        cur = _exec(conn, "SELECT 1 FROM processed_wamids WHERE wamid=?", (wamid,))
        return cur.fetchone() is not None
    finally:
        conn.close()


def mark_wamid_processed(wamid: str) -> None:
    """Record a WhatsApp message ID as processed (idempotent)."""
    conn = _connect()
    try:
        _exec(
            conn,
            "INSERT INTO processed_wamids (wamid, processed_at) VALUES (?, ?) ON CONFLICT (wamid) DO NOTHING",
            (wamid, _now()),
        )
        conn.commit()
    finally:
        conn.close()


def _mask_phone(phone: str) -> str:
    if not phone:
        return "****"
    if len(phone) <= 4:
        return "*" * len(phone)
    return "*" * (len(phone) - 4) + phone[-4:]


# Decide backend and log loudly at startup before creating the table.
_determine_backend()

# Create table on import so state survives across app restarts.
try:
    init_db()
except Exception as e:
    logger.warning(f"init_db failed: {e}; lead-state operations will fail at runtime")
