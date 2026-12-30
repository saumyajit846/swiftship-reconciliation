import pandas as pd
import streamlit as st

from src.database import connect, init_db
from src.ingestion import ingest_all
from src.reconciliation import run_reconciliation
from src.customer_comms import generate_part_c
import json

st.set_page_config(
    page_title="SwiftShip | Reconciliation",
    page_icon="📦",
    layout="wide",
)

init_db()

# Bootstrap the demo dataset on a fresh deployment. Streamlit Cloud creates a
# fresh runtime, so do not depend on a pre-populated local SQLite file.
with connect() as conn:
    existing_orders = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    exceptions_table = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='exceptions'"
    ).fetchone()

if existing_orders == 0:
    ingest_all()
    run_reconciliation()
elif not exceptions_table:
    run_reconciliation()

st.title("SwiftShip | Logistics Reconciliation")
st.caption(
    "A single view of ERP orders, carrier tracking and billing exceptions."
)

with st.sidebar:
    st.header("Data pipeline")
    if st.button("Ingest / refresh source files", type="primary", use_container_width=True):
        result = ingest_all()
        reconciliation_result = run_reconciliation()
        st.success("Ingestion and reconciliation finished. Existing records were not duplicated.")
        st.json({"ingestion": result, "reconciliation": reconciliation_result})
    st.caption("The same source batch can be ingested repeatedly without increasing row counts.")

with connect() as conn:
    counts = {
        "ERP orders": conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0],
        "Tracking events": conn.execute("SELECT COUNT(*) FROM tracking_events").fetchone()[0],
        "Invoices": conn.execute("SELECT COUNT(*) FROM invoices").fetchone()[0],
        "Quarantined": conn.execute("SELECT COUNT(*) FROM quarantine").fetchone()[0],
    }
    quarantine_df = pd.read_sql_query(
        """SELECT source, record_key, reason, raw_record, quarantined_at
           FROM quarantine ORDER BY id DESC""",
        conn,
    )

st.subheader("Part A · Ingestion health")
cols = st.columns(4)
for col, (label, value) in zip(cols, counts.items()):
    col.metric(label, value)

st.markdown("### Quarantine queue")
if quarantine_df.empty:
    st.info("No records are currently quarantined. Use the sidebar to ingest the source files.")
else:
    st.dataframe(
        quarantine_df[["source", "record_key", "reason", "quarantined_at"]],
        use_container_width=True,
        hide_index=True,
    )
    with st.expander("Inspect original quarantined records"):
        st.dataframe(
            quarantine_df[["source", "record_key", "raw_record"]],
            use_container_width=True,
            hide_index=True,
        )

st.markdown("### Current pipeline status")
st.write(
    "Source records are validated before insertion. Duplicate webhook IDs and "
    "unreadable values are retained in quarantine with their original payload and reason. "
    "Orphan records remain available for the reconciliation stage so they can be reported as exceptions."
)
st.divider()
st.subheader("Part B · Reconciliation")
if st.button("Run reconciliation", type="primary"):
    result = run_reconciliation()
    st.success(f"Reconciliation complete: {result['exception_count']} exceptions found.")
    st.json(result)

with connect() as conn:
    exception_table_exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='exceptions'"
    ).fetchone()
    if exception_table_exists:
        exceptions_df = pd.read_sql_query(
            "SELECT id, exception_type, order_id, carrier, customer_tier, impact_usd, impact_priced, summary, details_json FROM exceptions ORDER BY impact_usd DESC, id",
            conn,
        )
    else:
        exceptions_df = pd.DataFrame()

if not exceptions_df.empty:
    quantified = exceptions_df.loc[exceptions_df["impact_priced"] == 1, "impact_usd"].sum()
    unpriced = int(((exceptions_df["exception_type"] == "SLA breach") & (exceptions_df["impact_priced"] == 0)).sum())
    sla_count = int((exceptions_df["exception_type"] == "SLA breach").sum())
    overcharge_count = int((exceptions_df["exception_type"] == "Billing overcharge").sum())
    order_count = counts["ERP orders"] or 1
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Quantified money at risk", f"${quantified:,.2f}")
    c2.metric("SLA breach rate", f"{sla_count / order_count:.1%}")
    c3.metric("Overcharges found", overcharge_count)
    c4.metric("Quarantined records", counts["Quarantined"])
    st.caption(f"{unpriced} SLA breaches have no dollar penalty attached because the carrier penalty schedule was not supplied.")

    st.markdown("#### Exceptions by type")
    summary_df = exceptions_df.groupby("exception_type", as_index=False).agg(
        exception_count=("id", "count"), impact_usd=("impact_usd", "sum")
    ).sort_values("impact_usd", ascending=False)
    st.dataframe(summary_df, use_container_width=True, hide_index=True)

    st.markdown("#### Filter exceptions")
    f1, f2, f3 = st.columns(3)
    type_options = ["All"] + sorted(exceptions_df["exception_type"].unique().tolist())
    carrier_options = ["All"] + sorted(exceptions_df["carrier"].unique().tolist())
    tier_options = ["All"] + sorted(exceptions_df["customer_tier"].unique().tolist())
    selected_type = f1.selectbox("Exception type", type_options)
    selected_carrier = f2.selectbox("Carrier", carrier_options)
    selected_tier = f3.selectbox("Customer tier", tier_options)
    filtered = exceptions_df.copy()
    if selected_type != "All": filtered = filtered[filtered["exception_type"] == selected_type]
    if selected_carrier != "All": filtered = filtered[filtered["carrier"] == selected_carrier]
    if selected_tier != "All": filtered = filtered[filtered["customer_tier"] == selected_tier]
    st.dataframe(
        filtered[["id", "exception_type", "order_id", "carrier", "customer_tier", "impact_usd", "summary"]],
        use_container_width=True, hide_index=True
    )
    if not filtered.empty:
        selected_id = st.selectbox("Inspect exception", filtered["id"].tolist(), format_func=lambda x: f"#{x} · {filtered.loc[filtered['id'] == x, 'exception_type'].iloc[0]} · {filtered.loc[filtered['id'] == x, 'order_id'].iloc[0]}")
        selected = filtered.loc[filtered["id"] == selected_id].iloc[0]
        st.markdown("#### Source records")
        with connect() as conn:
            order_row = conn.execute("SELECT * FROM orders WHERE order_id=?", (selected["order_id"],)).fetchone()
            event_rows = conn.execute("SELECT * FROM tracking_events WHERE order_id=? ORDER BY event_time", (selected["order_id"],)).fetchall()
            invoice_rows = conn.execute("SELECT * FROM invoices WHERE order_id=? ORDER BY invoice_date", (selected["order_id"],)).fetchall()
        left, middle, right = st.columns(3)
        with left:
            st.caption("ERP order")
            st.json(dict(order_row) if order_row else {"status": "No matching ERP order"})
        with middle:
            st.caption("Carrier tracking")
            st.dataframe(pd.DataFrame([dict(x) for x in event_rows]), use_container_width=True, hide_index=True)
        with right:
            st.caption("Billing ledger")
            st.dataframe(pd.DataFrame([dict(x) for x in invoice_rows]), use_container_width=True, hide_index=True)
        st.caption("Exception evidence")
        st.json(json.loads(selected["details_json"]))
else:
    st.info("Run reconciliation to calculate the four exception categories.")

st.divider()
st.subheader("Part C · Diagnosis and customer communication")
if st.button("Generate root-cause report and customer emails"):
    try:
        part_c_result = generate_part_c()
        st.success("Part C documents generated. Database grounding checks passed.")
        st.json(part_c_result)
    except Exception as exc:
        st.error(f"Could not generate Part C documents: {exc}")

for label, path in [("Root-cause diagnosis", "outputs/diagnosis.md"), ("Customer emails", "outputs/customer_emails.md")]:
    file_path = __import__("pathlib").Path(__file__).parent / path
    if file_path.exists():
        st.download_button(label=f"Download {label}", data=file_path.read_bytes(),
                           file_name=file_path.name, mime="text/markdown")

st.divider()
st.subheader("Part D · Customer handover")
handover_path = __import__("pathlib").Path(__file__).parent / "CUSTOMER_HANDOVER.md"
if handover_path.exists():
    st.download_button(
        label="Download customer handover pack",
        data=handover_path.read_bytes(),
        file_name="CUSTOMER_HANDOVER.md",
        mime="text/markdown",
    )
else:
    st.error("CUSTOMER_HANDOVER.md is missing from the deployment.")

st.caption("Billing tolerance is currently 5% (explicit implementation assumption). SLA penalty dollars remain unpriced because no penalty schedule was supplied in the assignment data.")
