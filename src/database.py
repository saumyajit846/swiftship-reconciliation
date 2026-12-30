"""SQLite schema and connection helpers."""
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "database" / "swiftship.db"


def connect():
    DB_PATH.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with connect() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS orders (
            order_id TEXT PRIMARY KEY, promised_at TEXT NOT NULL,
            order_value_usd REAL NOT NULL, customer_tier TEXT NOT NULL,
            carrier TEXT, contracted_rate_usd REAL NOT NULL, order_status TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS tracking_events (
            event_id TEXT PRIMARY KEY, order_id TEXT NOT NULL, carrier TEXT,
            status TEXT NOT NULL, event_time TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS invoices (
            invoice_id TEXT PRIMARY KEY, order_id TEXT NOT NULL, carrier TEXT,
            amount REAL NOT NULL, currency TEXT NOT NULL, invoice_date TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS quarantine (
            id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL,
            record_key TEXT, raw_record TEXT NOT NULL, reason TEXT NOT NULL,
            quarantined_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(source, record_key, reason)
        );
        """)
