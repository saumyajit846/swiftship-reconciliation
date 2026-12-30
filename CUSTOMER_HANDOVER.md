# SwiftShip Logistics — Customer Handover
**Prepared for:** VP of Operations  
**Scope:** Reconciliation of the supplied ERP, carrier-tracking and invoice batch  
**Status:** Initial findings. SwiftShip's system owners need to validate these before any production rollout.

## Executive diagnosis

I ran 60 ERP orders, 241 valid tracking events and 63 valid invoices through the pipeline. It found 37 exceptions.

| Exception | Cases | Quantified exposure |
|---|---:|---:|
| Billing overcharge / invalid shipment billing | 13 | $749.38 |
| Orphan or conflicting records | 5 | $88.00 |
| SLA breaches | 18 | Not priced |
| Stalled shipments | 1 | Not priced |
| **Total** | **37** | **$837.38 quantified** |

By carrier, BlueDart has the most money at risk at $349.67 from 11 exceptions. NorthStar has more exceptions (17) but less exposure, at $271.18. RapidFreight accounts for $216.53 from 7. The remaining two records have no known carrier and no priced impact.

I would look at these three first, because they carry the highest values:

1. **SS-0014 / INV-0014 ($128.78).** The ERP shows this order as Cancelled, but the carrier timeline has a Delivered event (EV-0014, 2026-11-11 06:00 UTC). The amount matches the contracted rate, so the rate isn't the problem. The concern is that we may be paying for a cancelled shipment.
2. **SS-0048 / INV-0048 ($124.76).** Same pattern: Cancelled in the ERP, Delivered on the carrier side (EV-0048, 2026-11-29 16:00 UTC), invoiced at the contracted rate. Please check the cancellation and the proof of delivery before accepting this charge.
3. **SS-0014 / INV-CANCEL-001 ($120.00).** This is a second invoice against the same cancelled order as item 1. Unless someone can confirm it is a separate, legitimate charge, I would dispute it as billing on a cancelled shipment and a possible duplicate.

**Savings opportunity:** The batch contains $837.38 of exposure that may be preventable or recoverable, provided the exceptions are confirmed and the disputes succeed. I can't call this a monthly saving, because the data doesn't say what period it covers. If it turns out to be one month of activity, treat the figure as a first estimate of the monthly opportunity. If not, we need a full 30 days of production data before quoting a monthly number. The 18 SLA breaches are not included in any dollar figure, since no carrier penalty schedule was provided.

## Day 1 and the next 30 days

### Day 1 — actions possible with the current pipeline
- Run ingestion and reconciliation on the latest approved exports.
- Go through the 13 billing exceptions and hold the disputed invoices until the carriers provide evidence.
- Start with the three cases above. Get the cancellation audit trails and proof of delivery.
- Give each of the 18 SLA breaches and the stalled shipment a named owner.
- Review the three quarantined records and correct the source data with the system owner. Keep the original payload and the exact rejection reason for each.
- Hold the carrier dispute notice and customer update until Operations has confirmed the case details.

### Weeks 2–4 — requires SwiftShip IT / ERP / carrier access
- Replace manual file uploads with scheduled, authenticated ERP and carrier-feed integrations.
- Get the official order-status and cancellation history, including who changed each status, what changed and when.
- Collect carrier contracts, rate cards, currency rules, approved tolerances and SLA penalty schedules.
- Agree one standard for order IDs, carrier codes, event IDs, time zones and invoice references across systems.
- Add feed-health alerts and retry/replay controls, with named owners and escalation paths.
- Reconcile a full 30-day production period, and have Finance validate the recoverable amounts before any monthly savings figure is published.

## Operations runbook

### If a carrier feed stops arriving
1. Find the time of the feed's last successful event and compare it with how often the feed should arrive.
2. Note the carrier, the affected time window, the last event ID and the impacted orders. Tell the carrier contact and the SwiftShip integration owner.
3. Don't mark anything as Delivered, or guess a final status, just because data is missing. Keep the affected shipments visible as data-delayed.
4. Ask for a replay or backfill starting from the last confirmed event. Keep the original event IDs and timestamps.
5. Load the data again through the idempotent pipeline and check that repeated event IDs haven't created duplicate tracking rows.
6. Run reconciliation again. Clear a stale-shipment exception only when a valid newer event has arrived. Anything still missing goes to the Operations lead.

### If quarantined records begin accumulating
1. Check how many records are in quarantine and group them by source and exact reason.
2. Look for schema changes, malformed values, unknown statuses, missing keys and duplicate event IDs.
3. Keep the raw payload. A rejected record should never be deleted or silently skipped.
4. Ask the source-system owner to fix it. Financial and shipment facts should only change through a correction that can be audited.
5. Send the corrected records through the same validation path, then confirm they were inserted and reconciled properly.
6. Escalate if the queue grows over two checks in a row, includes a priority or Enterprise shipment, or is blocking billing or SLA reporting.

## 30-day success measures

| KPI | Baseline from this batch | 30-day target |
|---|---:|---:|
| Quantified billing / orphan exposure | $837.38 | Cut confirmed preventable exposure by at least 50% against the first full 30-day baseline |
| Billing exceptions | 13 | All reviewed and assigned an owner; no confirmed duplicate or cancelled invoice paid without approval |
| SLA breaches | 18 | All assigned a carrier and tier; breach rate down at least 25% against the first full 30-day baseline |
| Stalled shipments | 1 | All alerted and assigned within one business hour of detection |
| Quarantined records | 3 | All triaged within one business day; none discarded silently |
| Feed reliability | Not measured | At least 99% of expected feed intervals received or formally escalated |
| Reconciliation coverage | 60 orders / 241 events / 63 invoices | Every received record traceable as accepted, duplicate or quarantined |

**A note on these targets:** They are proposals, not measured results. We should confirm the first complete 30-day baseline and then agree the targets with SwiftShip Operations, Finance and IT.

---
**Decision requested:** Please approve a joint Operations and Finance review of the $837.38 exposure, share the carrier contracts and the cancellation and proof-of-delivery records, and name IT owners for production feed access.