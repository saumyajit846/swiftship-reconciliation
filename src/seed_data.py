"""Generate deterministic, intentionally messy SwiftShip sample data."""
from __future__ import annotations
import csv
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RNG = random.Random(20261230)
CARRIERS = ["NorthStar", "BlueDart", "RapidFreight"]
STATUSES = ["PickedUp", "InTransit", "OutForDelivery", "Delivered"]
BASE = datetime(2026, 11, 1, 8, 0, tzinfo=timezone.utc)


def write_seed_data() -> None:
    DATA.mkdir(exist_ok=True)
    orders = []
    for i in range(1, 61):
        created = BASE + timedelta(hours=i * 13)
        promised = created + timedelta(days=RNG.choice([2, 3, 4]))
        carrier = RNG.choice(CARRIERS)
        orders.append({
            "order_id": f"SS-{i:04d}",
            "promised_at": promised.strftime("%Y-%m-%d %H:%M:%S"),
            "order_value_usd": round(RNG.uniform(250, 4200), 2),
            "customer_tier": "Enterprise" if i % 4 == 0 else "Standard",
            "carrier": "" if i in (9, 37) else carrier,
            "contracted_rate_usd": round(RNG.uniform(35, 180), 2),
            "order_status": "Cancelled" if i in (14, 48) else "Active",
        })
    # Mixed date formats are intentional.
    orders[4]["promised_at"] = datetime.strptime(orders[4]["promised_at"], "%Y-%m-%d %H:%M:%S").strftime("%d/%m/%Y %H:%M")
    orders[17]["promised_at"] = datetime.strptime(orders[17]["promised_at"], "%Y-%m-%d %H:%M:%S").strftime("%m-%d-%Y %I:%M %p")
    with (DATA / "orders.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(orders[0].keys()))
        writer.writeheader(); writer.writerows(orders)

    events = []
    for i, order in enumerate(orders, start=1):
        start = datetime.strptime(order["promised_at"], "%d/%m/%Y %H:%M") if i == 5 else None
        # Use order creation timeline, independent of mixed promised date representation.
        created = BASE + timedelta(hours=i * 13)
        for j, status in enumerate(STATUSES):
            event_time = created + timedelta(hours=j * 18 + RNG.randint(0, 5))
            events.append({
                "event_id": f"EV-{i:04d}-{j+1}",
                "order_id": order["order_id"],
                "carrier": order["carrier"] or RNG.choice(CARRIERS),
                "status": status,
                "event_time": event_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
            })
    # Add deliberate out-of-order event and duplicate event ID.
    events[7]["event_time"] = "2026-11-01T01:00:00Z"
    events.append(dict(events[10]))
    # Orphan webhook.
    events.append({"event_id": "EV-ORPHAN-001", "order_id": "SS-9999", "carrier": "NorthStar", "status": "Delivered", "event_time": "2026-12-20T10:00:00Z"})
    # Unknown status should be quarantined.
    events.append({"event_id": "EV-BAD-001", "order_id": "SS-0001", "carrier": "NorthStar", "status": "Teleporting", "event_time": "2026-12-20T10:00:00Z"})
    with (DATA / "tracking_events.json").open("w", encoding="utf-8") as f:
        json.dump(events, f, indent=2)

    invoices = []
    for i, order in enumerate(orders, start=1):
        amount = order["contracted_rate_usd"]
        currency = "USD"
        if i % 9 == 0:
            currency, amount = "EUR", round(amount / 0.92, 2)
        elif i % 11 == 0:
            currency, amount = "INR", round(amount / 0.012, 2)
        if i in (6, 21, 39):
            amount = round(amount * 1.45, 2)  # deliberate overcharge
        invoices.append({
            "invoice_id": f"INV-{i:04d}", "order_id": order["order_id"],
            "carrier": order["carrier"] or "NorthStar", "amount": round(amount, 2),
            "currency": currency, "invoice_date": "2026-12-15",
        })
    # A second invoice for an order and a bill for a cancelled order.
    invoices.append({"invoice_id": "INV-DUP-001", "order_id": "SS-0006", "carrier": "NorthStar", "amount": 95.00, "currency": "USD", "invoice_date": "2026-12-16"})
    invoices.append({"invoice_id": "INV-CANCEL-001", "order_id": "SS-0014", "carrier": "BlueDart", "amount": 120.00, "currency": "USD", "invoice_date": "2026-12-16"})
    invoices.append({"invoice_id": "INV-ORPHAN-001", "order_id": "SS-9998", "carrier": "RapidFreight", "amount": 88.00, "currency": "USD", "invoice_date": "2026-12-16"})
    invoices.append({"invoice_id": "INV-BAD-001", "order_id": "SS-0002", "carrier": "NorthStar", "amount": "not-a-number", "currency": "USD", "invoice_date": "2026-12-16"})
    with (DATA / "invoices.json").open("w", encoding="utf-8") as f:
        json.dump(invoices, f, indent=2)
    print(f"Seeded {len(orders)} orders, {len(events)} tracking events and {len(invoices)} invoices in {DATA}")

if __name__ == "__main__":
    write_seed_data()
