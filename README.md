# SwiftShip Logistics Reconciliation

A small, reproducible reconciliation application for the AntBox Forward Deployed Engineer take-home assignment.

## Stack
- Python 3.11+
- SQLite
- Pandas
- Streamlit
- Plotly (available for dashboard visualisations)

## Run locally

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m src.seed_data
python -m src.check_ingestion
python -m src.check_reconciliation
streamlit run app.py
```

If PowerShell blocks activation, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in that terminal, then activate again.

## Reconciliation assumptions
- Invoice currency conversion: USD 1.00, EUR 1.09, INR 1/83. These rates are explicitly configured in `src/reconciliation.py` for this synthetic exercise.
- Billing tolerance: 5% above the contracted rate. The assignment does not specify a tolerance, so this is a configurable implementation assumption, not a claim about a real contract.
- A subsequent invoice for an order is treated as a duplicate invoice and its full USD value is considered at risk.
- Any invoice against a cancelled shipment is considered fully at risk.
- Orphan invoices are included in quantified exposure at their converted invoice value.
- SLA breaches are counted and tier-labelled, but their penalty dollars are left unpriced because the assignment data does not include a carrier penalty schedule. No unsupported penalty rate is invented.
- A shipment is stalled when its latest chronological status is `PickedUp`, `InTransit`, `Delayed` or `OutForDelivery` and its last update is more than 48 hours before the reconciliation timestamp.

## Part A
Source files are in `data/`. Ingestion validates records, retains invalid records in the `quarantine` table and uses unique keys to avoid duplicate inserts when the same batch is reloaded.

## Part B
Click **Run reconciliation** in the Streamlit application. The engine detects SLA breaches, billing overcharges, stalled shipments and orphan/conflicting records. Amounts are calculated in Python with `Decimal` and stored in SQLite. The dashboard supports filtering by carrier, customer tier and exception type, with source records shown side by side.

Run `python -m src.check_reconciliation` to verify all four categories and repeatability.

## Part D
`CUSTOMER_HANDOVER.md` summarises verified exception counts and quantified exposure, a Day 1 / 30-day action plan, operational runbooks, and proposed KPIs. The $837.38 is exposure in the supplied batch, not a verified monthly saving because the seed data does not define a reporting period.

## Deploy on Streamlit Community Cloud

1. Push this folder to a public GitHub repository.
2. In Streamlit Community Cloud, create an app from that repository.
3. Set the main file path to `app.py`.
4. Deploy. On a fresh runtime, the app creates its SQLite database, ingests the included source files and builds the reconciliation table automatically.
5. Confirm the public app URL opens in an incognito window without a login.

The SQLite database is intentionally excluded from Git. The app bootstraps it from the version-controlled source files at first launch. Streamlit Community Cloud's local filesystem is not a durable production database; this is suitable for the assignment demo, not a production multi-user deployment.
