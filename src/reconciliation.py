"""Deterministic reconciliation rules for SwiftShip's three source systems.

All financial calculations are performed in Python using Decimal. The source
brief does not provide a carrier SLA penalty schedule, so SLA exceptions are
reported with an unpriced impact rather than an invented dollar estimate.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from .database import connect

# The assignment does not specify a billing tolerance. Keep this explicit and
# configurable; 5% is an implementation assumption, not a supplied contract term.
BILLING_TOLERANCE = Decimal("0.05")
FX_TO_USD = {
    "USD": Decimal("1.00"),
    "EUR": Decimal("1.09"),
    "INR": Decimal(1) / Decimal("83.00"),
}
STATUS_RANK = {
    "PickedUp": 1,
    "InTransit": 2,
    "Delayed": 2,
    "OutForDelivery": 3,
    "Delivered": 4,
}
IN_TRANSIT_STATUSES = {"PickedUp", "InTransit", "Delayed", "OutForDelivery"}
CENT = Decimal("0.01")


def money(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def to_usd(amount: Any, currency: str) -> Decimal:
    code = str(currency).upper()
    if code not in FX_TO_USD:
        raise ValueError(f"Unsupported currency for reconciliation: {code}")
    return (Decimal(str(amount)) * FX_TO_USD[code]).quantize(
        CENT, rounding=ROUND_HALF_UP
    )


def parse_timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _add_exception(rows: list[dict], *, exception_type: str, order_id: str | None,
                   carrier: str | None, tier: str | None, impact: Decimal = Decimal("0.00"),
                   impact_priced: bool = True, summary: str, details: dict) -> None:
    rows.append({
        "exception_type": exception_type,
        "order_id": order_id,
        "carrier": carrier or "Unknown",
        "customer_tier": tier or "Unknown",
        "impact_usd": float(money(impact)),
        "impact_priced": int(impact_priced),
        "summary": summary,
        "details_json": json.dumps(details, sort_keys=True),
    })


def build_exceptions(conn: sqlite3.Connection, as_of: datetime | None = None) -> list[dict]:
    """Evaluate all four exception categories against the current database."""
    as_of = as_of or datetime.now(timezone.utc)
    if as_of.tzinfo is None:
        as_of = as_of.replace(tzinfo=timezone.utc)
    as_of = as_of.astimezone(timezone.utc)

    orders = {
        row["order_id"]: dict(row)
        for row in conn.execute("SELECT * FROM orders").fetchall()
    }
    events_by_order: dict[str, list[dict]] = {}
    for row in conn.execute("SELECT * FROM tracking_events ORDER BY event_time, event_id"):
        events_by_order.setdefault(row["order_id"], []).append(dict(row))
    invoices_by_order: dict[str, list[dict]] = {}
    all_invoices = [dict(row) for row in conn.execute(
        "SELECT * FROM invoices ORDER BY invoice_date, invoice_id"
    ).fetchall()]
    for invoice in all_invoices:
        invoices_by_order.setdefault(invoice["order_id"], []).append(invoice)

    exceptions: list[dict] = []

    # 1. SLA breach: latest chronological Delivered event must be on/before promise.
    # An order with no Delivered event is overdue once its promised timestamp passes.
    for order_id, order in orders.items():
        timeline = events_by_order.get(order_id, [])
        latest_event = max(
            timeline,
            key=lambda e: (parse_timestamp(e["event_time"]), e["event_id"]),
        ) if timeline else None
        promised = parse_timestamp(order["promised_at"])
        is_delivered = latest_event is not None and latest_event["status"] == "Delivered"
        breach = (
            parse_timestamp(latest_event["event_time"]) > promised
            if is_delivered else as_of > promised and order["order_status"].lower() != "cancelled"
        )
        if breach:
            _add_exception(
                exceptions, exception_type="SLA breach", order_id=order_id,
                carrier=order["carrier"], tier=order["customer_tier"],
                impact=Decimal("0.00"), impact_priced=False,
                summary="Delivered after the promised time." if is_delivered else
                        "Past the promised time and latest tracking status is not Delivered.",
                details={
                    "promised_at": order["promised_at"],
                    "delivery_at": latest_event["event_time"] if is_delivered else None,
                    "latest_tracking_status": latest_event["status"] if latest_event else None,
                    "customer_tier": order["customer_tier"],
                    "financial_note": "SLA penalty schedule was not supplied; dollar penalty is unpriced.",
                },
            )

    # 2. Billing: convert every invoice to USD, then compare with the contracted rate.
    for order_id, invoices in invoices_by_order.items():
        order = orders.get(order_id)
        if order is None:
            # Orphan invoices are handled in the orphan/conflict category below.
            continue
        sorted_invoices = sorted(invoices, key=lambda x: (x["invoice_date"], x["invoice_id"]))
        seen_for_order = 0
        for invoice in sorted_invoices:
            seen_for_order += 1
            amount_usd = to_usd(invoice["amount"], invoice["currency"])
            contract = money(order["contracted_rate_usd"])
            if order["order_status"].lower() == "cancelled":
                risk = amount_usd
                reason = "Invoice raised against a cancelled shipment."
            elif seen_for_order > 1:
                risk = amount_usd
                reason = "Additional invoice for an order that already has an invoice."
            else:
                permitted = (contract * (Decimal("1.00") + BILLING_TOLERANCE)).quantize(
                    CENT, rounding=ROUND_HALF_UP
                )
                risk = max(Decimal("0.00"), amount_usd - permitted).quantize(CENT)
                reason = "Invoice exceeds contracted rate plus 5% tolerance."
            if risk > 0:
                _add_exception(
                    exceptions, exception_type="Billing overcharge", order_id=order_id,
                    carrier=invoice["carrier"] or order["carrier"], tier=order["customer_tier"],
                    impact=risk, summary=reason,
                    details={
                        "invoice_id": invoice["invoice_id"],
                        "invoice_date": invoice["invoice_date"],
                        "invoice_amount_original": invoice["amount"],
                        "invoice_currency": invoice["currency"],
                        "invoice_amount_usd": str(amount_usd),
                        "contracted_rate_usd": str(contract),
                        "tolerance_percent": 5,
                        "overcharge_usd": str(risk),
                    },
                )

    # 3. Stalled: latest update is older than 48 hours and latest status is in transit.
    for order_id, timeline in events_by_order.items():
        order = orders.get(order_id)
        if order is None or not timeline:
            continue
        latest = max(timeline, key=lambda e: (parse_timestamp(e["event_time"]), e["event_id"]))
        age_hours = (as_of - parse_timestamp(latest["event_time"])).total_seconds() / 3600
        if latest["status"] in IN_TRANSIT_STATUSES and age_hours > 48:
            _add_exception(
                exceptions, exception_type="Stalled shipment", order_id=order_id,
                carrier=latest["carrier"] or order["carrier"], tier=order["customer_tier"],
                summary=f"Latest status is {latest['status']} with no newer update for {age_hours:.1f} hours.",
                details={
                    "latest_event_id": latest["event_id"],
                    "latest_status": latest["status"],
                    "latest_event_at": latest["event_time"],
                    "hours_without_update": round(age_hours, 1),
                    "threshold_hours": 48,
                },
            )

    # 4. Orphans and contradictions: no ERP match, or chronological status regression.
    for event in [e for rows in events_by_order.values() for e in rows]:
        if event["order_id"] not in orders:
            _add_exception(
                exceptions, exception_type="Orphan or conflict", order_id=event["order_id"],
                carrier=event["carrier"], tier=None,
                summary="Tracking event has no matching ERP order.",
                details={"event_id": event["event_id"], "event_time": event["event_time"],
                         "status": event["status"], "source": "tracking_events"},
            )

    for invoice in all_invoices:
        if invoice["order_id"] not in orders:
            amount_usd = to_usd(invoice["amount"], invoice["currency"])
            _add_exception(
                exceptions, exception_type="Orphan or conflict", order_id=invoice["order_id"],
                carrier=invoice["carrier"], tier=None, impact=amount_usd,
                summary="Invoice has no matching ERP order; full invoice amount is at risk.",
                details={"invoice_id": invoice["invoice_id"], "invoice_date": invoice["invoice_date"],
                         "invoice_amount_usd": str(amount_usd), "source": "invoices"},
            )

    # ERP/tracking contradiction: a shipment cancelled in ERP must not have
    # a carrier timeline that reports it as delivered. Keep this separate from
    # billing so operations can investigate the lifecycle mismatch directly.
    for order_id, order in orders.items():
        if order["order_status"].strip().lower() != "cancelled":
            continue
        timeline = events_by_order.get(order_id, [])
        delivered = [e for e in timeline if e["status"] == "Delivered"]
        if delivered:
            delivered_event = max(
                delivered,
                key=lambda e: (parse_timestamp(e["event_time"]), e["event_id"]),
            )
            _add_exception(
                exceptions, exception_type="Orphan or conflict", order_id=order_id,
                carrier=delivered_event["carrier"] or order["carrier"],
                tier=order["customer_tier"], impact=Decimal("0.00"),
                summary="ERP marks shipment Cancelled, but carrier tracking reports Delivered.",
                details={
                    "erp_order_status": order["order_status"],
                    "promised_at": order["promised_at"],
                    "tracking_event_id": delivered_event["event_id"],
                    "tracking_status": delivered_event["status"],
                    "tracking_event_at": delivered_event["event_time"],
                    "financial_note": "Status conflict only; any invoice exposure is counted separately under Billing overcharge.",
                },
            )

    for order_id, timeline in events_by_order.items():
        if order_id not in orders or len(timeline) < 2:
            continue
        chronological = sorted(timeline, key=lambda e: (parse_timestamp(e["event_time"]), e["event_id"]))
        previous = chronological[0]
        for current in chronological[1:]:
            # A lower-ranked state after a later-ranked state is contradictory.
            if STATUS_RANK[current["status"]] < STATUS_RANK[previous["status"]]:
                order = orders[order_id]
                _add_exception(
                    exceptions, exception_type="Orphan or conflict", order_id=order_id,
                    carrier=current["carrier"] or order["carrier"], tier=order["customer_tier"],
                    summary="Tracking status moved backwards in event-time order.",
                    details={"previous_event_id": previous["event_id"],
                             "previous_status": previous["status"],
                             "previous_event_at": previous["event_time"],
                             "conflicting_event_id": current["event_id"],
                             "conflicting_status": current["status"],
                             "conflicting_event_at": current["event_time"]},
                )
                break
            previous = current

    return exceptions


def run_reconciliation(as_of: datetime | None = None) -> dict:
    """Rebuild the persisted exception table and return summary metrics."""
    with connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS exceptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                exception_type TEXT NOT NULL,
                order_id TEXT,
                carrier TEXT NOT NULL,
                customer_tier TEXT NOT NULL,
                impact_usd REAL NOT NULL DEFAULT 0,
                impact_priced INTEGER NOT NULL DEFAULT 1,
                summary TEXT NOT NULL,
                details_json TEXT NOT NULL
            )
        """)
        conn.execute("DELETE FROM exceptions")
        rows = build_exceptions(conn, as_of=as_of)
        conn.executemany("""
            INSERT INTO exceptions
            (exception_type, order_id, carrier, customer_tier, impact_usd,
             impact_priced, summary, details_json)
            VALUES (:exception_type, :order_id, :carrier, :customer_tier,
                    :impact_usd, :impact_priced, :summary, :details_json)
        """, rows)
        total = conn.execute(
            "SELECT COALESCE(SUM(impact_usd), 0) FROM exceptions WHERE impact_priced=1"
        ).fetchone()[0]
        unpriced_sla = conn.execute(
            "SELECT COUNT(*) FROM exceptions WHERE exception_type='SLA breach' AND impact_priced=0"
        ).fetchone()[0]
        by_type = [dict(r) for r in conn.execute("""
            SELECT exception_type, COUNT(*) AS exception_count,
                   ROUND(SUM(CASE WHEN impact_priced=1 THEN impact_usd ELSE 0 END), 2) AS impact_usd
            FROM exceptions GROUP BY exception_type ORDER BY impact_usd DESC, exception_count DESC
        """).fetchall()]
        by_carrier = [dict(r) for r in conn.execute("""
            SELECT carrier, COUNT(*) AS exception_count,
                   ROUND(SUM(CASE WHEN impact_priced=1 THEN impact_usd ELSE 0 END), 2) AS impact_usd
            FROM exceptions GROUP BY carrier ORDER BY impact_usd DESC
        """).fetchall()]
    return {
        "exception_count": len(rows),
        "quantified_at_risk_usd": round(float(total), 2),
        "unpriced_sla_breaches": int(unpriced_sla),
        "by_type": by_type,
        "by_carrier": by_carrier,
    }
