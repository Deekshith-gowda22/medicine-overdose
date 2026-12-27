import sqlite3
from pathlib import Path


def get_conn(db_path: str) -> sqlite3.Connection:
    p = Path(db_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(p)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str) -> None:
    with get_conn(db_path) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS alerts (
                alert_id TEXT PRIMARY KEY,
                recipient_email TEXT NOT NULL,
                mobile_target TEXT NOT NULL,
                risk_score REAL NOT NULL,
                risk_level TEXT NOT NULL,
                status TEXT NOT NULL,
                ack_token TEXT NOT NULL,
                smtp_accepted INTEGER DEFAULT 0,
                imap_seen INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                acknowledged_at TEXT
            )
        """)