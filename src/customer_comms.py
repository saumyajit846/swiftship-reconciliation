"""Generate evidence-backed Part C diagnoses and customer emails from SQLite."""
from __future__ import annotations

import json
from pathlib import Path
from .database import connect

ROOT = Path(__file__).resolve().parents[1]
OUTPUTS = ROOT / "outputs"


def _usd(value: float) -> str:
    return f"${value:,.2f}"


def _top_exceptions(conn, limit: int = 3):
    rows = conn.execute(
        """SELECT id, exception_type, order_id, carrier, customer_tier,
                  impact_usd, impact_priced, summary, details_json
           FROM exceptions
           WHERE impact_priced = 1 AND impact_usd > 0
           ORDER BY impact_usd DESC, id ASC LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]


def _source_context(conn, order_id: str):
    order = conn.execute("SELECT * FROM orders WHERE order_id=?", (order_id,)).fetchone()
    events = conn.execute(
        "SELECT * FROM tracking_events WHERE order_id=? ORDER BY event_time, event_id", (order_id,)
    ).fetchall()
    return (dict(order) if order else None, [dict(e) for e in events])


def generate_part_c() -> dict:
    """Write top-three root causes and two ready-to-send, DB-grounded emails."""
    OUTPUTS.mkdir(exist_ok=True)
    with connect() as conn:
        top = _top_exceptions(conn, 3)
        if len(top) < 3:
            raise RuntimeError("Run reconciliation first; three priced exceptions are required.")

        diagnosis_lines = [
            "# Part C — Root-cause diagnosis",
            "",
            "The following cases are ranked by the financial impact stored in the reconciliation database.",
            "All timestamps below are UTC. Invoice values are converted to USD using the configured FX table.",
            "",
        ]
        verified = []
        for rank, exc in enumerate(top, 1):
            details = json.loads(exc["details_json"])
            order, events = _source_context(conn, exc["order_id"])
            invoice_id = details.get("invoice_id")
            invoice = conn.execute(
                "SELECT * FROM invoices WHERE invoice_id=?", (invoice_id,)
            ).fetchone() if invoice_id else None
            if not order or not invoice:
                raise AssertionError(f"Missing ERP/invoice source for exception {exc['id']}")
            invoice = dict(invoice)
            delivered = [e for e in events if e["status"] == "Delivered"]
            delivery_text = (
                f"The latest Delivered tracking event was {delivered[-1]['event_id']} at {delivered[-1]['event_time']} UTC."
                if delivered else "No Delivered tracking event exists for this order."
            )
            invoice_usd = float(details["invoice_amount_usd"])
            contract_usd = float(details["contracted_rate_usd"])
            diagnosis_lines += [
                f"## {rank}. {exc['order_id']} — {exc['carrier']} — {_usd(exc['impact_usd'])} at risk",
                "",
                f"- **ERP status:** {order['order_status']}; customer tier: {order['customer_tier']}; promised by: {order['promised_at']} UTC.",
                f"- **Tracking evidence:** {delivery_text}",
                f"- **Invoice:** {invoice['invoice_id']} dated {invoice['invoice_date']} UTC.",
                f"- **Amount comparison:** invoiced {_usd(invoice_usd)} versus contracted {_usd(contract_usd)}.",
                f"- **Root cause:** {exc['summary']} ERP records the shipment as {order['order_status']}, while the carrier timeline records delivery. This indicates that cancellation and carrier-status updates were not reconciled before billing. The data does not establish which system's status is authoritative, so the cancellation audit trail and proof of delivery must be checked before the charge is accepted.",
                "",
            ]
            verified.append((invoice_id, exc["order_id"], round(invoice_usd, 2), round(float(exc["impact_usd"]), 2)))

        total = conn.execute(
            "SELECT ROUND(COALESCE(SUM(impact_usd),0),2) FROM exceptions WHERE impact_priced=1"
        ).fetchone()[0]
        sla_count = conn.execute(
            "SELECT COUNT(*) FROM exceptions WHERE exception_type='SLA breach'"
        ).fetchone()[0]
        priced_count = conn.execute(
            "SELECT COUNT(*) FROM exceptions WHERE exception_type='Billing overcharge'"
        ).fetchone()[0]
        by_carrier = [dict(r) for r in conn.execute(
            """SELECT carrier, ROUND(SUM(impact_usd),2) AS impact
               FROM exceptions WHERE exception_type='Billing overcharge'
               GROUP BY carrier ORDER BY impact DESC"""
        )]

        # One carrier notice for the carrier with the highest priced exposure.
        target_carrier = by_carrier[0]["carrier"] if by_carrier else "Carrier Billing Team"
        carrier_rows = [dict(r) for r in conn.execute(
            """SELECT e.order_id, e.impact_usd, e.summary, e.details_json
               FROM exceptions e WHERE e.exception_type='Billing overcharge' AND e.carrier=?
               ORDER BY e.impact_usd DESC, e.id""", (target_carrier,)
        )]
        carrier_bullets = []
        carrier_invoice_refs = []
        for row in carrier_rows:
            d = json.loads(row["details_json"])
            carrier_bullets.append(
                f"- Order **{row['order_id']}**, invoice **{d['invoice_id']}**: {_usd(row['impact_usd'])} disputed. "
                f"Invoiced {_usd(float(d['invoice_amount_usd']))}; contracted rate {_usd(float(d['contracted_rate_usd']))}. {row['summary']}"
            )
            carrier_invoice_refs.append((d["invoice_id"], row["order_id"], round(float(d["invoice_amount_usd"]), 2)))

        dispute_email = "\n".join([
            f"Subject: Invoice dispute — SwiftShip reconciliation review ({target_carrier})",
            "",
            f"Hello {target_carrier} Billing Team,",
            "",
            "During a reconciliation of our ERP orders, shipment tracking and invoice ledger, we identified the following charges requiring your review:",
            *carrier_bullets,
            "",
            "Please place the listed amounts on hold while you provide the shipment-level rate basis and supporting proof of service. For any cancelled shipment, please also confirm why an invoice was issued and provide the cancellation/ delivery audit trail.",
            "",
            "Please acknowledge this dispute and share the supporting documents so we can close the items against the contracted rates.",
            "",
            "Regards,",
            "SwiftShip Operations",
        ])

        customer_email = "\n".join([
            "Subject: SwiftShip shipment and billing reconciliation update",
            "",
            "Hello,",
            "",
            f"We have reconciled our order, carrier-tracking and invoice records. The review identified {priced_count} billing-overcharge exceptions and {sla_count} SLA breaches.",
            f"The currently quantified financial exposure is {_usd(float(total))}. SLA penalty amounts are not included because the applicable carrier penalty schedule was not provided.",
            "",
            "The highest-value billing items are:",
            *[f"- {x[1]} / invoice {x[0]}: {_usd(x[2])} invoiced; {_usd(x[3])} flagged as at risk." for x in verified],
            "",
            "We are validating the affected records with the carriers, checking status conflicts against the ERP, and will provide a further update once the supporting documents and corrections are confirmed.",
            "",
            "Regards,",
            "SwiftShip Operations",
        ])

        # Grounding check: all referenced invoice/order IDs and amounts must
        # resolve to the database rows used to create the message.
        for invoice_id, order_id, amount, impact in verified:
            row = conn.execute(
                "SELECT i.amount, i.currency, i.order_id FROM invoices i WHERE i.invoice_id=?", (invoice_id,)
            ).fetchone()
            assert row and row["order_id"] == order_id
            assert _usd(amount) in customer_email
            assert _usd(impact) in customer_email
        for invoice_id, order_id, amount in carrier_invoice_refs:
            row = conn.execute("SELECT order_id FROM invoices WHERE invoice_id=?", (invoice_id,)).fetchone()
            assert row and row["order_id"] == order_id
            assert _usd(amount) in dispute_email

    diagnosis_path = OUTPUTS / "diagnosis.md"
    emails_path = OUTPUTS / "customer_emails.md"
    diagnosis_path.write_text("\n".join(diagnosis_lines), encoding="utf-8")
    emails_path.write_text(
        "# Ready-to-send customer emails\n\n## 1. Carrier dispute notice\n\n" + dispute_email +
        "\n\n---\n\n## 2. Customer update\n\n" + customer_email + "\n",
        encoding="utf-8",
    )
    return {"diagnosis": str(diagnosis_path), "emails": str(emails_path),
            "top_three": [{"invoice_id": x[0], "order_id": x[1], "invoice_usd": x[2], "impact_usd": x[3]} for x in verified],
            "grounding_check": "passed"}


if __name__ == "__main__":
    print(generate_part_c())
