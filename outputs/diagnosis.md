# Part C — Root-cause diagnosis

The following cases are ranked by the financial impact stored in the reconciliation database.
All timestamps below are UTC. Invoice values are converted to USD using the configured FX table.

## 1. SS-0014 — BlueDart — $128.78 at risk

- **ERP status:** Cancelled; customer tier: Standard; promised by: 2026-11-10 22:00:00 UTC.
- **Tracking evidence:** The latest Delivered tracking event was EV-0014-4 at 2026-11-11 06:00:00 UTC.
- **Invoice:** INV-0014 dated 2026-12-15 00:00:00 UTC.
- **Amount comparison:** invoiced $128.78 versus contracted $128.78.
- **Root cause:** Invoice raised against a cancelled shipment. ERP records the shipment as Cancelled, while the carrier timeline records delivery. This indicates that cancellation and carrier-status updates were not reconciled before billing. The data does not establish which system's status is authoritative, so the cancellation audit trail and proof of delivery must be checked before the charge is accepted.

## 2. SS-0048 — NorthStar — $124.76 at risk

- **ERP status:** Cancelled; customer tier: Enterprise; promised by: 2026-11-29 08:00:00 UTC.
- **Tracking evidence:** The latest Delivered tracking event was EV-0048-4 at 2026-11-29 16:00:00 UTC.
- **Invoice:** INV-0048 dated 2026-12-15 00:00:00 UTC.
- **Amount comparison:** invoiced $124.76 versus contracted $124.76.
- **Root cause:** Invoice raised against a cancelled shipment. ERP records the shipment as Cancelled, while the carrier timeline records delivery. This indicates that cancellation and carrier-status updates were not reconciled before billing. The data does not establish which system's status is authoritative, so the cancellation audit trail and proof of delivery must be checked before the charge is accepted.

## 3. SS-0014 — BlueDart — $120.00 at risk

- **ERP status:** Cancelled; customer tier: Standard; promised by: 2026-11-10 22:00:00 UTC.
- **Tracking evidence:** The latest Delivered tracking event was EV-0014-4 at 2026-11-11 06:00:00 UTC.
- **Invoice:** INV-CANCEL-001 dated 2026-12-16 00:00:00 UTC.
- **Amount comparison:** invoiced $120.00 versus contracted $128.78.
- **Root cause:** Invoice raised against a cancelled shipment. ERP records the shipment as Cancelled, while the carrier timeline records delivery. This indicates that cancellation and carrier-status updates were not reconciled before billing. The data does not establish which system's status is authoritative, so the cancellation audit trail and proof of delivery must be checked before the charge is accepted.
