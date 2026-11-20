# Data Quality Report

- One-page report of data problems and handling
- B compiles; all contribute

## A — Emails, delivery photos, rate card, rule book (Ralph, 17 Nov)

| Problem found | Evidence | How the app handles it |
|---|---|---|
| Customers' claims contradict the records: 33 of 82 complaints (block numbers 0 of 17 match; "still in transit" 0 of 16) | [email findings §4](../05-Reviews/email_observations_2026-11-17.md#4-customer-claims-do-not-match-the-records) | Quotes the record with its source, never the customer's claim |
| Almost no photo evidence: all 80 photos are Oct–Nov 2025, complaints Mar–Jun 2026. Only 1 complaint (order 22574) has a photo, 8 months older, probably a different order | [email findings §3](../05-Reviews/email_observations_2026-11-17.md#3-almost-no-proof-of-delivery-to-tally-against) · [trap T-A06](../05-Reviews/trap_list_2026-11-16.md#a--unstructured-sources-found-16-nov-2026-ralph--developer-a) | Says "no POD on file" (client answer Q04); never reuses another order's photo |
| Same order number in both systems: 47 of 82 complaint numbers fit old and new; no email says which | [data audit A2](../05-Reviews/data_audit_2026-11-16.md#a2-complaint-emails-90) · [trap T-A01](../05-Reviews/trap_list_2026-11-16.md#a--unstructured-sources-found-16-nov-2026-ralph--developer-a) | Never picks silently: date check, then the client's case log (73 of 79 senders listed with an order ref), else asks. B's order lookup |
| Delivery slips disagree with the database or themselves: cash amounts differ on all 9 slips that mention cash; 7 say "left outside" yet are signed | [data audit A3](../05-Reviews/data_audit_2026-11-16.md#a3-pod-scans-80) | Shows both values, each with its source (agreed 17 Nov) |
| Rule book missing from the zip; only one rate card (from 1 Apr 2026) for 17,195 earlier orders; weight bands overlap at 3 and 10 kg | [package check](../05-Reviews/package_reconciliation_2026-11-16.md) · [data audit A4](../05-Reviews/data_audit_2026-11-16.md#a4-rate-card-1) · [client answers](../00-Biz_Requirements/client_qa_v02.xlsx) | Asked the client: rule book received; April card used for all orders, labelled "applied retrospectively, per client"; upper band limit inclusive (Q06/Q07) |

Every fact carries its source (file, photo field, email position or Excel row: [citation format](../02-Design/contracts_2026-11-16.md#1-citation-shared-by-every-a-tool)).
The AI read all 80 photos and the rate card once for US$0.32 and matched the database on every key field, 80 of 80 ([cost log](api_spend.md)).

## B — Structured sources (Jenn Fang, 17 Nov)

Read-only checks executed against local MySQL, the supplied Case Log, and GPS.
Findings are observations; cleaning and application handling below are not yet
implemented. Detailed methods, limitations, and follow-up findings are in the
[B audit](jenn-structured-data-audit.md).

| Problem / observation | Verified evidence | Required handling |
|---|---|---|
| Order numbers repeat across systems | 11,499 shared numbers; no duplicate composite identities | Match using `system_version` + `order_id` |
| Some orders lack delivery evidence | 1,031: 782 IN_TRANSIT, 249 LOST; no orphan delivery references | Distinguish missing evidence from failed attempts |
| Driver names are not unique | Six repeated-name groups; 40 unique, nonblank driver codes | Join/report using stable IDs/codes |
| Postal format does not establish correctness | All 25,833 codes pass six-digit formatting | Preserve text; semantic validity remains unverified |
| Case numbers conceal duplicate candidates | 505 unique case numbers; three identical groups excluding Case No involve eight rows and five extra copies | Preserve all raw rows; review business deduplication |
| Dates use mixed representations | 63 slash-date cells have ambiguous day/month interpretation | Preserve originals; confirm convention before reporting |
| Attribution is incomplete | 45 blank zones, 59 blank drivers | Retain unknowns unless evidence supports attribution |
| Money uses mixed representations | Refunds: 111 numeric, 43 prefix text, 19 suffix text, 332 blank; vouchers: 61 numeric, 444 blank | Parse explicitly using decimal-safe amounts; blanks are not zero |
| GPS observations conflict | Four same-driver/timestamp groups contain different locations and speeds; eight records involved; no identical observations | Preserve both observations and source-line references; flag conflicts instead of silently selecting one |
| GPS time alignment is unresolved | Converted SGT hours are 23:00–14:59 versus delivery hours 07:00–22:59; hypothetical +8h raises same-driver proximity within ±60 minutes from 6,359 to 11,834 of 24,802 records | Preserve raw timestamps; keep +8h diagnostic only pending stronger evidence; disclose alignment uncertainty |

These are source observations and proposed safe handling, not implemented
cleaning or proof that every row is resolved.

## B — Developer B executed verification

Native MySQL and the repeatable case loaders currently verify:

| Check | Executed result | Status |
|---|---:|---|
| Instructor `orders` | 25,833 | Verified |
| Instructor `drivers` | 40 | Verified |
| Instructor `deliveries` | 24,802 | Verified |
| Raw case rows | 505 | Verified |
| Canonical clean cases | 500 | Verified after the 3 client-confirmed duplicate groups |
| Raw-to-canonical memberships | 505 | Verified |
| Unmapped source rows | 0 | Verified |
| Merged duplicate memberships | 5 | Verified |
| Ambiguous Opened dates after day-first parsing | 0 | Implemented under client Q23 |
| July Opened cases | 4 | Verified and included |
| Unknown zones | 5 | Address-town population leaves 5 unresolved |
| Unknown drivers | 38 | Evidence-backed latest-delivery resolution leaves 38 unresolved |
| Refund values > S$50 without PN approval | 5 | Conservative guide-gap flag |
| Refund values > S$50 with PN approval | 14 | Conservative approved flag |
| COD categories needing evidence | 47 | Not assessed |
| Late categories needing delivery evidence | 128 | Not assessed |

Run `python database/check_clean_cases.py --database merlion_express`
for the 12 Developer B reconciliation and edge checks. Rerun both loaders and repeat
the check before claiming the cleaned dataset is publication-ready.

Current limitations:

- Delivery/driver joins are implemented for evidence-backed latest deliveries; 38 drivers remain unresolved.
- Guide-gap fields are conservative classifications, not final compliance decisions.
- Address-derived zone mapping is incomplete; blank/unrecognized zones remain Unknown.
- GPS alignment and corporate monthly-count analytics remain unimplemented.
- 5 clean cases remain without a reviewed reporting zone.
- 38 clean cases remain without a resolved driver; 462 currently have evidence-backed or previously resolved driver IDs.
- 75 clean cases remain without a fully resolved system/order identity.
- No corporate account/month count is verified from the workbook; 0 accounts are confirmed.
- Cross-source COD, late-delivery and policy gaps remain unassessed until SQL/POD/guide evidence is joined.
- The 500 canonical count is verified under `client-dedup-v1`; revised rules require
  an explicit new run and preserved prior membership history.
