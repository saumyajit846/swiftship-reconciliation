# SwiftShip Logistics — Customer Handover
**Prepared for:** VP of Operations  
**Scope:** Reconciliation of the supplied ERP, carrier-tracking and invoice batch  
**Status:** Initial findings; production rollout requires SwiftShip system-owner validation

## Executive diagnosis

The pipeline processed **60 ERP orders, 241 valid tracking events and 63 valid invoices** and identified **37 exceptions**.

| Exception | Cases | Quantified exposure |
|---|---:|---:|
| Billing overcharge / invalid shipment billing | 13 | $749.38 |
| Orphan or conflicting records | 5 | $88.00 |
| SLA breaches | 18 | Not priced |
| Stalled shipments | 1 | Not priced |
| **Total** | **37** | **$837.38 quantified** |

The largest carrier exposure is **BlueDart: $349.67 across 11 exceptions**, followed by **NorthStar: $271.18 across 17** and **RapidFreight: $216.53 across 7**. Two records have an unknown carrier and no priced impact.

The three highest-value items to investigate first are:

1. **SS-0014 / INV-0014 — $128.78:** ERP marks the order Cancelled, while the carrier timeline contains a Delivered event (EV-0014, 2026-11-11 06:00 UTC). The invoice equals the contracted rate; the risk is that a cancelled shipment was billed, not a rate overcharge.
2. **SS-0048 / INV-0048 — $124.76:** ERP marks the order Cancelled, while the carrier timeline contains a Delivered event (EV-0048, 2026-11-29 16:00 UTC). The invoice equals the contracted rate; validate cancellation and proof of delivery before accepting the charge.
3. **SS-0014 / INV-CANCEL-001 — $120.00:** A second invoice was raised against the same cancelled order. Confirm whether it is a separate legitimate charge; otherwise dispute it as a cancelled-shipment and possible duplicate-billing item.

**Savings opportunity:** The supplied batch contains **$837.38 of quantified exposure that may be prevented or recovered** if the exceptions are confirmed and successfully disputed. The assignment data does not define the batch's reporting period, so this is not a verified monthly saving. If the batch represents one month, it is the initial monthly opportunity; otherwise, use a complete 30-day production baseline before stating a monthly run rate. The 18 SLA breaches remain unpriced because no carrier penalty schedule was supplied.

## Day 1 and the next 30 days

### Day 1 — actions possible with the current pipeline
- Run ingestion and reconciliation against the latest approved exports.
- Review the 13 billing exceptions and place disputed invoices on hold pending carrier evidence.
- Prioritise the three cases above; obtain cancellation audit trails and proof-of-delivery records.
- Assign owners for all 18 SLA breaches and the one stalled shipment.
- Review the three quarantined records, correct source data with the system owner, and retain each original payload and exact reason.
- Send the carrier dispute notice and customer update only after Operations confirms the case details.

### Weeks 2–4 — requires SwiftShip IT / ERP / carrier access
- Establish scheduled, authenticated ERP and carrier-feed integrations instead of manual file uploads.
- Obtain authoritative order-status and cancellation history, including who/what changed a status and when.
- Obtain carrier contracts, rate cards, currency rules, tolerance approvals and SLA penalty schedules.
- Agree on canonical order IDs, carrier codes, event IDs, time zones and invoice references across systems.
- Add feed-health alerts, retry/replay controls and named owners/escalation paths.
- Reconcile a complete 30-day production period and validate recoverable amounts with Finance before publishing a monthly savings figure.

## Operations runbook

### If a carrier feed stops arriving
1. Check the feed's last successful event time against its expected delivery cadence.
2. Record the carrier, affected time window, last event ID and impacted orders; notify the carrier contact and SwiftShip integration owner.
3. Do not mark shipments Delivered or infer a final status from missing data. Keep affected shipments visible as data-delayed.
4. Request a replay/backfill from the last confirmed event checkpoint. Preserve original event IDs and timestamps.
5. Re-ingest through the idempotent pipeline; verify repeated event IDs do not create duplicate tracking rows.
6. Re-run reconciliation. Clear stale-shipment exceptions only when valid newer events arrive; escalate unresolved gaps to the Operations lead.

### If quarantined records begin accumulating
1. Review the quarantine count and group records by source and exact reason.
2. Check for schema changes, malformed values, unknown statuses, missing keys or duplicate event IDs.
3. Preserve the raw payload; never delete or silently skip a rejected record.
4. Assign correction to the source-system owner. Do not alter financial or shipment facts without an auditable source correction.
5. Replay corrected records through the same validation path and verify both insertion and reconciliation outcome.
6. Escalate if the queue grows across two consecutive checks, affects a priority/Enterprise shipment, or blocks billing/SLA reporting.

## 30-day success measures

| KPI | Baseline from this batch | 30-day target |
|---|---:|---:|
| Quantified billing / orphan exposure | $837.38 | Reduce confirmed preventable exposure by at least 50% versus the first full 30-day baseline |
| Billing exceptions | 13 | 100% reviewed and assigned an owner; no confirmed duplicate/cancelled invoice paid without approval |
| SLA breaches | 18 | 100% assigned a carrier and tier; reduce breach rate by at least 25% versus the first full 30-day baseline |
| Stalled shipments | 1 | 100% alerted and assigned within one business hour of detection |
| Quarantined records | 3 | 100% triaged within one business day; no record silently discarded |
| Feed reliability | Not measured | At least 99% of expected feed intervals received or formally escalated |
| Reconciliation coverage | 60 orders / 241 events / 63 invoices | 100% of received records has a traceable accepted, duplicate or quarantined outcome |

**Measurement note:** Targets are proposed operating targets, not measured outcomes. Confirm the first complete 30-day baseline and agree targets with SwiftShip Operations, Finance and IT.

---
**Decision requested:** Approve a joint Operations–Finance review of the $837.38 quantified exposure, provide carrier contracts and cancellation/POD evidence, and nominate IT owners for production feed access.
