# Frontend consumer contract — DRAFT (D → C)

**Proposed by:** Jeffrey (D). **Reviewer:** John (C); Jenn (B) for the weekly section. **Status:** ✅ Agreed and implemented — HTTP-01–03/06 frozen 17 Nov, weekly (§3) implemented live with B's confirmed definitions (issue #73, PR #75); §6.3's unimplemented proposals remain open below.
**Date:** 17 Nov 2026 (SGT).

`contracts_2026-11-16.md` says route paths and JSON schemas are C's decision. This file records **what the React UI currently expects**, so C can confirm, rename or reject fields. If C changes a name, only `frontend/src/api/client.js` (and the mock fixtures) need editing.

All examples are synthetic.

## 1. Routes the UI calls (proposed)

> ✅ Implemented: all six routes are implemented in `backend/api_service/app.py` and called by `frontend/src/api/client.js`; five have frontend call functions and health has no screen caller yet.

| Purpose | Method + path | Body / query |
|---|---|---|
| Triage a complaint | `POST /api/complaints` | `{ "email_text": "...", "session_id": null }` |
| Follow-up / clarification | `POST /api/sessions/{session_id}/messages` | `{ "message": "...", "selected_candidate": {"system_version": "v1", "order_id": 97042} }` (either field) |
| Recover session after restart | `GET /api/sessions/{session_id}` | — |
| Weekly view | `GET /api/weekly?week_start=YYYY-MM-DD` | — |
| List available weeks | `GET /api/weekly/weeks` | — |
| Health | `GET /api/health` | — |

Errors: any non-2xx with body `{ "error": { "code": "DEPENDENCY_UNAVAILABLE", "message": "...", "retryable": true } }`. The UI shows **Retry** only when `retryable` is true.

## 2. Complaint / session response

> ✅ Implemented as drafted, with the recorded §5 deltas: `evidence.status` also allows `ambiguous`, recovery adds `messages`, candidates resolve against live MySQL, and the §3.2 HTTP error mappings are implemented.

```json
{
  "request_id": "req-…",
  "session_id": "sess-…",
  "status": "found | ambiguous | partial | not_found | refused | failed",
  "complaint": { "category": "Late delivery", "claims": ["…"], "citations": [1] },
  "order": { "system_version": "v2", "order_id": 98101, "customer": "Mr T*** (masked)", "postal_code": "5****0",
             "zone": "North-East", "driver_code": "DRV107", "promised_date": "2026-03-09", "citations": [2] },
  "candidates": [ { "system_version": "v1", "order_id": 97042, "created": "2026-01-21", "status": "DELIVERED",
                    "zone": "West", "postal_code": "6****8", "evidence_for": "…", "citations": [2] } ],
  "clarification": { "question": "…", "hint": "…" },
  "evidence": [ { "key": "delivery | pod | gps | rate | policy", "title": "…", "status": "found | not_found | partial | failed",
                  "summary": "…", "facts": [["Label", "Value"]], "citations": [3],
                  "gps": [{ "t": "15:40", "dist": 42 }], "deliveredAt": "15:42", "note": "…" } ],
  "conflicts": [ { "field": "Amount collected", "values": [{ "value": "S$22.00", "source": "POD card remark", "citation": 3 }], "note": "…" } ],
  "recommendation": { "action": "Refund | Re-deliver | Reject | Apology only | Compensate", "amount_sgd": 7.09,
                      "summary": "…", "rationale": "…", "approval_required": false, "approver": "Agent | Head of CX (PN)",
                      "citations": [6] },
  "abstention": { "reason": "…" },
  "guardrail": { "code": "POLICY_OVERRIDE_ATTEMPT", "pii_masked": ["NRIC"] },
  "follow_up_answer": "…",
  "limitations": ["…"],
  "citations": [ { "n": 1, "source_id": "email:…", "type": "document | sql | image | tabular | log",
                   "ref": "…path or table…", "locator": "body:char:12-96", "record_key": { "system_version": "v2", "order_id": 98101 },
                   "label": "Customer email" } ],
  "recovered": false
}
```

Rules the UI relies on:

1. `citations[].n` is a display number; every `citations: [n]` elsewhere must point to an entry in the list. The citation fields (`source_id`, `type`, `ref`, `locator`, `record_key`) follow Ralph's A contract §1.
2. `status` drives the banner: `refused` = guardrail refusal (deterministic); `not_found` = honest abstention; `failed` = dependency failure. HTTP 200 with `failed` is allowed and shows the error banner.
3. `recommendation` is `null` unless policy supports it. `abstention.reason` is shown instead.
4. Text fields arrive **already masked** (decision 16 Nov: B/C/D mask; the UI does not unmask or re-mask).
5. `evidence[].status = not_found` for POD after 1 Feb 2026 must say nothing was checked (client Q04).
6. Generic `system_version`/`order_id` names are used as-is (no `source_system` alias in the UI).

## 3. Weekly response (B computes, C exposes)

*17 Nov (late): HTTP-04/05 are implemented behind an injectable weekly source — production default unavailable (empty weeks, 503 with limitations), `evals/weekly_fixture.py` serves this shape for demo profiles. The definitions below are C's proposed defaults pending B's confirmation.* **22 Nov: ✅ implemented live — the weekly source reads B's MySQL views after a readiness check, with B's confirmed definitions (issue #73, PR #75), including `trend`, `by_category`/`by_resolution`, `zone_category` and money/approval metrics; `guide_gaps_to_check` is published alongside `guide_gaps` (Q31). The live source returns no numbered citations; the definitions list is the page's provenance.**

```json
{
  "period": { "week_start": "2026-02-16", "week_end": "2026-02-22", "timezone": "Asia/Singapore" },
  "definitions": [["Week", "…"], ["Complaint", "…"], ["Zone", "…"], ["Unknown", "…"]],
  "totals": { "rows_logged": 27, "complaints": 25, "duplicates_merged": 2, "compliments_excluded": 0,
              "unknown_zone": 4, "unknown_driver": 2, "refunds_sgd": 268.18, "vouchers_sgd": 130.0,
              "approvals_needed": 3, "approvals_missing": 0, "guide_gaps": 5 },
  "by_zone": [{ "zone": "North", "complaints": 6 }],
  "by_driver": [{ "driver_code": "DRV109", "complaints": 3, "main_zone": "Central", "top_category": "COD overcharge" }],
  "by_category": [{ "category": "Late delivery", "complaints": 7 }],
  "by_resolution": [{ "resolution": "Refund", "cases": 5 }],
  "zone_category": { "zones": ["North", "…", "Unknown"], "categories": ["Late delivery", "…"], "rows": [{ "zone": "North", "values": [1, 0, 2] }] },
  "trend": [{ "week_start": "2025-12-01", "total": 14, "by_zone": { "North": 3, "Unknown": 1 } }],
  "limitations": ["…"],
  "citations": [{ "n": 1, "source_id": "tabular:case_log", "type": "tabular", "ref": "…", "locator": "…", "label": "CS case log" }]
}
```

Zones are the five ops zones (North, North-East, East, Central, West) plus `Unknown` — **not** rate-card price bands (client Q03). `guide_gaps` = cases where the agent's resolution differs from Resolution Guide v2 (client Q02: "the guide is right and I want to see the gap"). B defines exactly how a gap is detected.

## 4. Questions for C / B

1. C: accept these paths, or give yours? Is `status` on the body plus HTTP codes for transport errors acceptable?
2. C: will evidence come back as display-ready `summary` + `facts`, or raw tool output the UI must format? (UI prefers display-ready, validated server-side.)
3. C: session IDs — returned on first response and kept in the browser (`localStorage`) for restart recovery. OK?
4. B: confirm weekly definitions (week boundary SGT Mon–Sun by date opened; duplicate rule; compliments excluded; zone from address).
5. B: which `guide_gaps` checks are feasible by 23–24 Nov (e.g. refund > $50 without PN approval; refunded claimed COD figure)?

## 5. C responses — contract decision, 17 Nov 2026 (SGT); B weekly update, 18 Nov 2026 (SGT)

Checked against the implemented source (`backend/api_service/`), not just the documents. HTTP-01/02/03 and health are **agreed and frozen as proposed**; see the [complaint/session handoff](../Archive/John_2026-11-17-complaint-session-api.md) and the [TOOL-05 handoff](../Archive/John_2026-11-17-tool05-sql-provider.md).

1. **§4.1 — paths and status handling: accepted as-is.** `POST /api/complaints`, `POST /api/sessions/{session_id}/messages`, `GET /api/sessions/{session_id}` and `GET /api/health` are implemented exactly as drafted, including the `email_text` body field, the six-value `status` enum and `Error{code, message, retryable}`. HTTP status for transport errors plus body `status` for domain outcome is confirmed; `HTTP 200 + status: failed` is allowed and must enter the error flow honouring `error.retryable`. **Weekly paths (§1 rows for HTTP-04/05): ✅ frozen and live with B's confirmed definitions (22 Nov).**
2. **§4.2 — display-ready evidence: accepted.** `evidence[].summary` and `facts: [label, value][]` arrive display-ready and are validated server-side before response; the UI never formats raw tool output. Known personal fields are withheld server-side; the UI does not unmask or re-mask (§2 rule 4 unchanged).
3. **§4.3 — session ID in `localStorage`: accepted.** Recovery (`HTTP-03`) returns the identical saved result with a fresh `request_id` and `recovered: true`, verified against a real server stop/restart on 17 Nov. The browser keeps only the last session ID.

4. **§4.4–4.5 — weekly contract: proposed by B, pending implementation and C publication.**

   John (C), as captain and API/publishing owner, decides and verifies these implementation mechanics:

   - loader validation, transaction/rollback behavior and reconciliation failures;
   - raw/source, canonical-case and raw-to-canonical membership lineage;
   - `transform_run_id`, active-published-run selection and historical snapshot publication;
   - weekly SQL view definitions and reconciled row/complaint/duplicate counts;
   - JSON fields and values for `Unknown`, unresolved dates and `not_checkable`;
   - limitations, citation structure and display-ready limitation text for D.

   B supplies reviewed cleaning/deduplication transformations and reconciled source data.
   C owns publication, API exposure and source/run consistency.
   D receives display-ready values and renders them without recalculating complaints,
   duplicates, zones, dates or guide gaps.

   Developer B's provisional counting contract is:

   - **Week:** Monday-Sunday, `Asia/Singapore`, by resolved `Date Opened`.
   - **Complaint:** one canonical complaint per approved case group. Follow-up calls or messages remain in the original case's Notes and do not create another complaint.
   - **Source/duplicate counts:** preserve all 505 source rows and explicit raw-to-canonical lineage. Do not publish 500 as an approved canonical complaint count until deduplication rules are reviewed and reconciled.
   - **Compliments:** exclude them from complaint, driver and zone totals.
   - **Zone:** North, North-East, East, Central, West or `Unknown`. The reporting zone comes from the delivery-address town; it is not a postal district or rate-card price band.
   - **Unknown attribution:** return `Unknown` for blank or unverified driver/zone values. Never infer or count an unknown as a zero.
   - **Ambiguous dates:** preserve the original representation and unresolved status. Exclude ambiguous dates from an authoritative week until an interpretation is reviewed.

   The initial guide-gap scope is evidence-supported checks for:

   - refunds above S$50 with missing or non-PN approval;
   - corporate accounts with 3+ complaints in a month requiring PN escalation;
   - COD overcharge based on collected amount minus the applicable handling fee;
   - late delivery compared with a verified promised date.

   Unsupported or insufficient-evidence checks use `not_checkable`; they must not produce an inferred gap or policy recommendation.

Deltas to record against the draft:

- **`evidence[].status` superset:** the implementation also allows `ambiguous` alongside `found | not_found | partial | failed`. Render it as a banner-level uncertainty state or treat as `partial`; either is acceptable.
- **`messages` field:** optionally present on recovery responses only (`[{role, text}]`, sanitised turn markers). Triage screens should ignore it.
- **Live data context:** candidates for HTTP-01/02 now resolve against live MySQL through C's TOOL-05 provider (11,499 shared v1/v2 order IDs make unqualified numbers ambiguous by design). Until D's per-feature demo/live profiles land, keep labelling per §7 of `api-catalog_v0.9.1.md` — demo profile may use fixtures; a configured live endpoint's responses must be labelled real.
- **Error shape note:** body-level `error` is `null` on normal outcomes and non-null for `failed`; the catalog §3.2 HTTP mappings (422/404/409/503/504/500) are implemented.

Weekly (§3): ✅ B's provisional counting contract above is implemented and applied live (confirmed 22 Nov);
C exposes HTTP-04/05 over the MySQL views after a readiness check, and D renders the returned
counts, unknowns and `not_checkable` states without recalculating them.

## 6. Client answers 19 Nov 2026 (SGT) — UI impact (D)

Source: the client's reply to batch 2 (Q09–Q33), sent to the team by email on 19 Nov and logged in the client Q&A sheet. This section records what the UI must show. Items marked **proposed** are not agreed; C (API) and B (weekly) decide the fields.

### 6.1 Triage screen

| Q | Client answer (summary) | UI rule | Status |
|---|---|---|---|
| Q10 | System amount = what should be collected; slip = what the driver wrote. Mismatch → flag for CS. | Show both amounts side by side in the conflicts card with their citations; no refund figure from either amount. | ✅ Live `conflicts` implemented (issue #46); live-data UI verification still to record |
| Q11 | Go with the records, but tell the agent the customer says otherwise. Address changes and customer photos → CS team. | Show the record as the fact and the customer's claim as a labelled claim; show "refer to CS" when the claim cannot be checked. | ✅ Implemented: record-vs-claim conflicts plus the live `referral` outcome (issue #61) |
| Q12 | Only a "V1"/"V2" prefix identifies the system; "#" and "ORD" do not. Check order date, name and phone; if still unclear, ask the customer. | Candidate cards show created date (and any masked fields the API returns); clarification copy says the agent should **confirm with the customer**, not guess. | ✅ Done in PRs #64/#65 (candidate cards, days hint, change-order copy) |
| Q14 | Item value needs the customer's receipt; delivery fee = rate card + GST; a video counts as a photo. | Show "receipt required" as a missing-evidence limitation when the API returns it; no item value is inferred. | ✅ Rendered from live `limitations` |
| Q16 | Flag any refund over $50 without approval; business customers known only by a quoted account number; count per calendar month. | Recommendation card shows the approval flag and approver when `approval_required` is true. | ✅ Live (TOOL-12 assessment + approval flag) |
| Q17, Q29 | Overdue in-transit parcels, and "delivered" with no POD where the customer says it never came → send to the CS team to trace straight away. | Show a "Refer to CS for trace" outcome with its reason; no Reject without POD. | ✅ Resolved as a live `referral` outcome with its reason (issue #61 item 4), not a new action value |
| Q20 | A readable slip is right; a signature shows someone signed, not who. "Left outside" + signed → flag. | POD card keeps "signed ≠ recipient identity" wording; the flag appears as a conflict or limitation from the API. | ✅ Verified on live data (PRs #64–#66, 22 Nov test record) |
| Q32 | Keep the customer's email unstored. | Recovery keeps the empty form and the privacy note. | ✅ Matches current UI (PR #19) |
| Q33 | Link a repeat contact to the existing case when the customer quotes the case number or it is clearly the same complaint about the same order. | Show "linked to case …" when the API returns a link. | 🚧 **Proposed** field still open — see §6.3 |

### 6.2 Weekly screen

| Q | Client answer (summary) | UI rule | Status |
|---|---|---|---|
| Q21, Q28 | Count clearly identical complaints once; keep all rows visible. The three exact groups count as one each. | Show complaints and rows logged as separate figures, with duplicates merged. | ✅ Live (`rows_logged`, `complaints`, `duplicates_merged` — PR #74) |
| Q23, Q24 | Dates are day-first; include July, by date opened. | No UI change; B/C apply the rules. Definitions panel shows the text C returns. | ✅ Live definitions from B's confirmed rules |
| Q26 | No zone from the address → use the agent's zone from the log and show that it came from the log; otherwise Unknown. | Mark log-derived zones (e.g. "from case log") next to the zone figures. | 🚧 **Proposed** field still open — weekly uses case-log attribution where evidence is missing, but publishes no explicit provenance count |
| Q30 | Show both the number of complaints and complaints per 100 deliveries where totals exist. | Add a rate next to counts in the zone and driver views; "—" when the API returns null. | 🚧 **Proposed** field still open — see §6.3; UI work for D |
| Q31 | Show confirmed guide gaps, and the ones still to check as a separate number. | Two KPI tiles: confirmed gaps and to-check (B's `not_checkable` scope). | ✅ Implemented: `guide_gaps_to_check` published alongside `guide_gaps` (live + fixture) |

### 6.3 Proposed additions for C/B (not agreed)

| Proposal | For | Purpose | Status (22 Nov) |
|---|---|---|---|
| `recommendation.action` value `Refer to CS` (descriptive only; no execution), with the reason in `rationale` | C | Q17, Q29 trace referrals; Q11 unverifiable claims | ✅ Implemented as the `referral` outcome with reason instead of a new action value |
| Optional `linked_case: {case_no, reason}` on `ComplaintResult` | C | Q33 repeat contacts | Open |
| `by_zone[].per_100_deliveries` and `by_driver[].per_100_deliveries`, nullable | B/C | Q30 rates | Open |
| `totals.guide_gaps_confirmed` and `totals.guide_gaps_to_check`, nullable (replacing or alongside `guide_gaps`) | B/C | Q31 separate totals | ✅ `guide_gaps_to_check` implemented alongside `guide_gaps` |
| `totals.zone_from_log` (count), or `by_zone[].from_log` | B/C | Q26 provenance marker | Open |

D renders whatever C publishes and does not recalculate counts, rates, gaps, dates or zones (§5.4).
