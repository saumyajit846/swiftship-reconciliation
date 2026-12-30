"""Quick Part A verification. Run: python -m src.check_ingestion"""
from .database import connect, init_db
from .ingestion import ingest_all


def snapshot():
    with connect() as conn:
        return {
            table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in ("orders", "tracking_events", "invoices", "quarantine")
        }


def main():
    init_db()
    first = ingest_all()
    after_first = snapshot()
    second = ingest_all()
    after_second = snapshot()

    assert after_first == after_second, (
        f"Repeat ingestion changed database counts: {after_first} -> {after_second}"
    )
    assert after_first["orders"] >= 50
    assert after_first["tracking_events"] >= 150
    assert after_first["invoices"] >= 50

    with connect() as conn:
        duplicate_count = conn.execute(
            """SELECT COUNT(*) FROM quarantine
               WHERE source='tracking_events'
               AND reason LIKE 'Duplicate webhook event_id%'"""
        ).fetchone()[0]
        invalid_count = conn.execute(
            """SELECT COUNT(*) FROM quarantine
               WHERE source='invoices' AND reason LIKE 'could not convert%'"""
        ).fetchone()[0]

    assert duplicate_count >= 1, "Duplicate webhook was not quarantined"
    assert invalid_count >= 1, "Invalid invoice amount was not quarantined"

    print("PART A CHECK PASSED")
    print("Database counts:", after_first)
    print("Second ingestion: no new rows")
    print("Duplicate webhook and invalid invoice: quarantined")


if __name__ == "__main__":
    main()
