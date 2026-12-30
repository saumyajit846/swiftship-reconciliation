"""Validated, idempotent ingestion for the three source systems."""
import csv
import json
from datetime import datetime
from pathlib import Path

from .database import connect

ROOT = Path(__file__).resolve().parents[1]
VALID_STATUSES = {"PickedUp", "InTransit", "Delayed", "OutForDelivery", "Delivered"}
FX_TO_USD = {"USD": 1.0, "EUR": 1.09, "INR": 1 / 83.0}


def parse_date(value):
    """Parse the date formats intentionally present in the seed files."""
    formats = (
        "%Y-%m-%d %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%m-%d-%Y %I:%M %p",
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%d",
    )
    for fmt in formats:
        try:
            return datetime.strptime(value, fmt).isoformat(sep=" ")
        except (ValueError, TypeError):
            continue
    raise ValueError(f"Unsupported date format: {value!r}")


def quarantine(conn, source, key, record, reason):
    """Keep the original record and a precise, repeat-safe failure reason."""
    conn.execute(
        """INSERT OR IGNORE INTO quarantine
           (source, record_key, raw_record, reason) VALUES (?, ?, ?, ?)""",
        (source, str(key or "unknown"), json.dumps(record, sort_keys=True), reason),
    )


def _required(row, field, source):
    value = row.get(field)
    if value is None or not str(value).strip():
        raise ValueError(f"Missing required field: {field}")
    return str(value).strip()


def ingest_all():
    """Load source files without duplicating accepted rows on repeated runs."""
    with connect() as conn:
        # ERP orders: a missing carrier is retained as NULL so reconciliation can
        # surface it as a data conflict rather than silently losing the order.
        with (ROOT / "data" / "orders.csv").open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                try:
                    order_id = _required(row, "order_id", "orders")
                    promised = parse_date(_required(row, "promised_at", "orders"))
                    tier = _required(row, "customer_tier", "orders")
                    if tier not in {"Enterprise", "Standard"}:
                        raise ValueError(f"Invalid customer_tier: {tier}")
                    order_value = float(_required(row, "order_value_usd", "orders"))
                    contracted_rate = float(_required(row, "contracted_rate_usd", "orders"))
                    if order_value < 0 or contracted_rate < 0:
                        raise ValueError("Order value and contracted rate cannot be negative")
                    order_status = _required(row, "order_status", "orders")
                    carrier = (row.get("carrier") or "").strip() or None
                    conn.execute(
                        """INSERT OR IGNORE INTO orders
                           VALUES (?, ?, ?, ?, ?, ?, ?)""",
                        (order_id, promised, order_value, tier, carrier,
                         contracted_rate, order_status),
                    )
                except (ValueError, TypeError) as exc:
                    quarantine(conn, "orders", row.get("order_id"), row, str(exc))

        events = json.loads(
            (ROOT / "data" / "tracking_events.json").read_text(encoding="utf-8")
        )
        seen_event_ids = set()
        for row in events:
            event_id = row.get("event_id")
            try:
                event_id = _required(row, "event_id", "tracking_events")
                if event_id in seen_event_ids:
                    quarantine(
                        conn, "tracking_events", event_id, row,
                        f"Duplicate webhook event_id in source batch: {event_id}",
                    )
                    continue
                seen_event_ids.add(event_id)
                order_id = _required(row, "order_id", "tracking_events")
                status = _required(row, "status", "tracking_events")
                if status not in VALID_STATUSES:
                    raise ValueError(f"Unknown tracking status: {status}")
                event_time = parse_date(_required(row, "event_time", "tracking_events"))
                conn.execute(
                    """INSERT OR IGNORE INTO tracking_events
                       VALUES (?, ?, ?, ?, ?)""",
                    (event_id, order_id, row.get("carrier"), status, event_time),
                )
            except (ValueError, TypeError) as exc:
                quarantine(conn, "tracking_events", event_id, row, str(exc))

        invoices = json.loads(
            (ROOT / "data" / "invoices.json").read_text(encoding="utf-8")
        )
        for row in invoices:
            try:
                invoice_id = _required(row, "invoice_id", "invoices")
                order_id = _required(row, "order_id", "invoices")
                currency = _required(row, "currency", "invoices").upper()
                if currency not in FX_TO_USD:
                    raise ValueError(f"Unsupported currency: {currency}")
                amount = float(_required(row, "amount", "invoices"))
                if amount < 0:
                    raise ValueError("Invoice amount cannot be negative")
                invoice_date = parse_date(_required(row, "invoice_date", "invoices"))
                conn.execute(
                    """INSERT OR IGNORE INTO invoices
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (invoice_id, order_id, row.get("carrier"), amount,
                     currency, invoice_date),
                )
            except (ValueError, TypeError) as exc:
                quarantine(conn, "invoices", row.get("invoice_id"), row, str(exc))

        counts = {
            "orders": conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0],
            "tracking_events": conn.execute("SELECT COUNT(*) FROM tracking_events").fetchone()[0],
            "invoices": conn.execute("SELECT COUNT(*) FROM invoices").fetchone()[0],
            "quarantined": conn.execute("SELECT COUNT(*) FROM quarantine").fetchone()[0],
        }
    return counts
