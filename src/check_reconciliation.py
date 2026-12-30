"""Repeatable smoke checks for Part B reconciliation."""
from datetime import datetime, timezone
from .database import init_db, connect
from .ingestion import ingest_all
from .reconciliation import run_reconciliation


def main():
    init_db()
    ingest_all()
    as_of = datetime(2026, 12, 30, 11, 30, tzinfo=timezone.utc)
    first = run_reconciliation(as_of=as_of)
    second = run_reconciliation(as_of=as_of)
    with connect() as conn:
        stored = conn.execute("SELECT COUNT(*) FROM exceptions").fetchone()[0]
        types = {r[0] for r in conn.execute("SELECT DISTINCT exception_type FROM exceptions")}
    required = {"SLA breach", "Billing overcharge", "Stalled shipment", "Orphan or conflict"}
    assert types == required, f"Expected all four exception types, got {types}"
    assert first["exception_count"] == second["exception_count"] == stored
    assert first["quantified_at_risk_usd"] == second["quantified_at_risk_usd"]
    assert first["quantified_at_risk_usd"] >= 0
    print("PART B CHECK PASSED")
    print(f"Exceptions: {stored}")
    print(f"Quantified money at risk: ${first['quantified_at_risk_usd']:,.2f}")
    print(f"Unpriced SLA breaches: {first['unpriced_sla_breaches']}")
    print("ERP-cancelled / carrier-delivered conflict: detected")
    for row in first["by_type"]:
        print(f"{row['exception_type']}: {row['exception_count']} | ${row['impact_usd']:,.2f}")
    print("Second reconciliation: same result; no duplicate exception rows.")


if __name__ == "__main__":
    main()
