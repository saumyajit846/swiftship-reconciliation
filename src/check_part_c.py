"""Validate generated Part C documents against the SQLite source records."""
from pathlib import Path
from .customer_comms import generate_part_c
from .database import connect


def main():
    result = generate_part_c()
    diagnosis = Path(result["diagnosis"]).read_text(encoding="utf-8")
    emails = Path(result["emails"]).read_text(encoding="utf-8")
    assert result["grounding_check"] == "passed"
    assert len(result["top_three"]) == 3
    with connect() as conn:
        for item in result["top_three"]:
            invoice = conn.execute(
                "SELECT order_id FROM invoices WHERE invoice_id=?", (item["invoice_id"],)
            ).fetchone()
            assert invoice and invoice["order_id"] == item["order_id"]
            assert item["invoice_id"] in diagnosis and item["invoice_id"] in emails
    assert "Carrier dispute notice" in emails
    assert "Customer update" in emails
    assert "2026-11-11 06:00:00" in diagnosis
    print("PART C CHECK PASSED")
    print("Top 3 exceptions are linked to real invoice and ERP records.")
    print("Both customer emails generated; ID/amount grounding checks passed.")
    print(f"Diagnosis: {result['diagnosis']}")
    print(f"Emails: {result['emails']}")


if __name__ == "__main__":
    main()
