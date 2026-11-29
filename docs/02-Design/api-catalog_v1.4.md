# Capstone API catalog

- **Version:** 1.4
- **Reviewed:** 20 Nov 2026 (SGT) by John; updated 22 and 24 Nov 2026 (SGT).
- **Status:** ✅ Complaint triage and Weekly Insights run live on MySQL with cited evidence, deterministic assessments, guardrails and B's confirmed weekly definitions; answer phrasing is optional, and model token spend is logged, budgeted and shown weekly (§6.1).

One Python HTTP API connects the React screens to internal SQL, file-backed evidence and RAG services. Existing Python tools are identified separately from the HTTP layer; this document does not claim the demo acceptance checks are complete.

## 0. Version history

| Version | Date (SGT) | Changes |
|---|---|---|
| v0.9.1 | 16 Nov 2026 | First issued catalog (endpoint contracts and proposed tool names); now in `docs/Archive/`. |
| v1.0 | 17 Nov 2026 | Alignment pass with the 17 Nov handoffs: client answers Q01–Q08, TOOL-05 ownership move to C, HTTP-01–03/06 frontend contract frozen by D. |
| v1.1 | 20 Nov 2026 | Checkpoint-1 release: live MySQL triage and weekly endpoints, cited evidence, guardrails, error mapping, issues #44–#49 fixes (date cutoff, compliments, paste hygiene, conflicts, Wrong-address resolution), client-rules workbook as configuration. |
| v1.2 | 22 Nov 2026 | Adds §6.1 "Token spend design" (budget, logging schema, weekly display, known gaps); weekly totals gain `model_spend_usd` / `model_tokens` / `model_calls` (+ `_total` keys) from the file-backed spend log, plus the client-required batch-ingestion / complaint-flow split (`model_spend_batch_usd` / `model_spend_flow_usd`); the local log is seeded from the `api_spend.md` ledger (batch runs 16–17 Nov) and complaint-flow usage aligned to the 50-emails/day triage simulation (17–22 Nov); moved v1.1 to `docs/Archive/`; adds §6.2 documenting the optional LLM intent gate that enforces the Q40a enquiry guardrail. |
| v1.3 | 24 Nov 2026 | Enquiry gate (§6.2) tightened per the 24 Nov client ruling: the keyword stage decides by evidential weight — claims and problem vocabulary triage whatever the punctuation, a bare status/location question over recognised complaint vocabulary (e.g. "Where is my parcel for order 21475?") refuses deterministically without a model call, and only the unclassified remainder goes to the LLM stage (still fail-open); moved v1.2 to `docs/Archive/`. |
| v1.4 | 24 Nov 2026 | Widens the deterministic refusal of §6.2: any bare status/location question over an order reference refuses, not only questions over recognised complaint vocabulary ("Has my order 20978 arrived yet?" as well as "Where is my parcel for order 21475?"), so the fail-safe holds without a model and without depending on the classifier; moved v1.3 to `docs/Archive/`. |

## 1. Scope and conventions

| Boundary | Release design |
|---|---|
| Browser → backend | Six JSON endpoint contracts under `/api`; one FastAPI + Pydantic + Uvicorn service with pinned runtime requirements. Six endpoints are implemented and live; the weekly pair reads B's reviewed MySQL aggregates after a readiness check. |
| Backend → data services | Python function calls for identity, SQL/GPS, evidence retrieval, rates and policy. Internal tools are not additional browser endpoints. |
| Complaint orchestration | FastAPI routes call explicit Python service functions and persist completed turns in SQLite; the first cited flow is built and verified on this approach. LangGraph is a deferred internal design option. See the [complaint workflow decision](architecture_overall_v1.0.md#complaint-workflow-decision). |
| Preparation | Separate commands for initial database creation/seeding, case transformation, image/text ingestion and index publication. HTTP requests never trigger dataset reloads or paid image extraction. |
| Storage | MySQL operational/case tables and weekly views; four JSONL evidence files; GPS/reference files; optional semantic index; implemented local SQLite sessions. |
| Deployment | Local assessed demo. Authentication is not implemented; session IDs identify conversations, not authenticated users. Public access and user-access controls require a separate design. |
| Effects | Recommendations only. No refund execution, customer messaging, operational edits, arbitrary SQL endpoint or ingestion/upload/admin API. Saving conversation state does not create a canonical complaint in weekly reporting. |

- Requests/responses use JSON and UTF-8. Public order identity is `{system_version: "v1" | "v2", order_id: integer}`; an order number alone is not unique.
- Calendar dates use `YYYY-MM-DD`; timestamps carry explicit offsets/UTC. Reporting uses `Asia/Singapore`. Money is calculated using decimal arithmetic; JSON amounts are SGD numbers or `null` when unknown.
- Each request has a server-generated `request_id`; complaint workflows also have an opaque `session_id`. A request ID is a trace identifier, not an idempotency guarantee.
- Text sent to embedding/answer models is minimised and masked. The local triage API returns the SQL customer name and postal code for verified orders and omits them from ambiguous candidates. Original evidence access follows the source-specific rules below.
- Existing source records may use `source_system`; adapters map it to `system_version` in public identities/citation keys without rewriting source IDs or locators.
- Raw/derived evidence, extraction caches, indexes, traces and sessions stay under git-ignored local paths. Share unmasked outputs privately; commit only synthetic API examples/fixtures. No model key belongs in `VITE_` variables.

## 2. HTTP endpoint catalog

The complaint submission, session messages, session retrieval, health and cited-image handlers are implemented. Use C's MySQL provider entry point for live triage; after identity resolution, the service gathers cached A POD/policy evidence and abstains from unsupported recommendations. The weekly handlers read the live MySQL source after a readiness check, with an injectable unavailable/fixture source for tests and demos. Five contracts have frontend call functions; health is declared in the route map and has no current screen caller.

| ID | Method and path | Request | Response / purpose | Code status |
|---|---|---|---|---|
| HTTP-01 | `POST /api/complaints` | `{email_text, session_id?}` | `ComplaintResult`; start triage, resolve candidates, gather evidence and recommend/clarify/abstain. | ✅ Live with cited order, delivery, GPS, POD, guide, email and rate evidence; paste hygiene, compliment handling, conflict warnings, identity confirmation and corporate-escalation checks are wired. Supported policy decisions cover late-delivery resolutions, trace referrals, Wrong-address rejects, verified COD-overcharge refunds and the re-deliver/item-missing/damaged guide outcomes, with logged client handling shown when it disagrees. |
| HTTP-02 | `POST /api/sessions/{session_id}/messages` | `{message?, selected_candidate?}` | `ComplaintResult`; continue the same complaint or select a candidate. | ✅ Live with MySQL candidate revalidation and SQLite session updates. Follow-ups use saved evidence and decisions with optional model phrasing. |
| HTTP-03 | `GET /api/sessions/{session_id}` | Path session ID | `ComplaintResult` plus `messages`, `recovered: true`; recover saved state. | ✅ Live with SQLite recovery of the saved result and sanitised message history. |
| HTTP-04 | `GET /api/weekly/weeks` | None | `{weeks: string[], timezone: "Asia/Singapore", synthetic?: boolean}`; ascending available week starts. | ✅ The live endpoint lists weeks represented by dated canonical cases in MySQL. It returns `503 DEPENDENCY_UNAVAILABLE` if the reporting inputs are unavailable. |
| HTTP-05 | `GET /api/weekly?week_start=YYYY-MM-DD` | Required query date | `WeeklyResult`; canonical complaint counts, trends, attribution and policy gaps. | ✅ The live endpoint returns MySQL totals with zone/driver/category/resolution breakdowns, a 12-week trend and money/approval/guide-gap metrics. It returns `404 NO_DATA` outside the published case coverage. |
| HTTP-06 | `GET /api/health` | None | Health/readiness result; safe dependency and feature availability, without paid model probes. | ✅ Live launcher check with configured feature flags and an overall `degraded` status. No frontend screen calls it. |

### HTTP-01 — submit a complaint

`email_text` is a nonblank string. Omitted/null `session_id` creates a conversation; an existing ID refers to that complaint context and must not silently overwrite another session. Normal follow-ups use HTTP-02; a supplied unknown session returns `404 SESSION_NOT_FOUND`.

Current implementation limits the complaint to 20,000 characters and returns `409 SESSION_CONFLICT` for an existing session submitted here; continue through HTTP-02 instead. Missing order references produce saved clarification without a lookup. Original complaint/follow-up text is withheld from persistence and responses because arbitrary personal names cannot yet be masked reliably; safe structured turn markers are stored instead.

A leading email `Date:` header supplies the order eligibility cutoff after conversion to a Singapore calendar date. An invalid, duplicate or future header returns `422 VALIDATION_ERROR`. A complaint pasted without headers may instead carry an optional `email_date` (`YYYY-MM-DD`); a supplied header and `email_date` must agree, and a future `email_date` is rejected. Without either, the live lookup uses the current Singapore date. The session retains a supplied date for reference clarification and candidate revalidation.

```json
{"email_text":"This is the 3rd late delivery for order 24709.","email_date":"2026-03-02","session_id":null}
```

Run deterministic input checks, resolve order candidates and request clarification when evidence cannot distinguish v1/v2. Retrieve facts at question time, compute rules in code, mask model context, validate the answer and save the resulting workflow state. Do not count a pasted email as a new canonical case or assume the customer's claim is verified.

A single date-eligible candidate is auto-selected only when the complaint record's customer matches the order's customer (case-log comparison, names withheld). A mismatch returns `ambiguous` with one candidate and asks the user to confirm the order number before any customer details are shown.

When sources disagree, `conflicts` shows both cited observations side by side (issue #46): the customer's claimed blocks and POD cash against the POD card and the order record, plus the customer's delivery-status and order-age claims against the recorded delivery and order date. Only structured claim values and body locators are kept; the email text itself is not stored.

Corporate accounts (`MERL-C-####`) follow client Q16/Q17: the verified count of logged complaints for the account in the complaint's calendar month comes from `clean_cases`; three or more require Head of CX approval on any recommendation. A "third time this month" claim in the email is never counted; with no logged history the API says the claim is unverified.

A compliment (`compliment` category, first classifier rule) needs no order lookup: the API answers `not_found` with "This is a compliment, not a complaint. No action needed. Pass the thanks to driver DRV-###." and never asks for an order. A compliment is not counted as a complaint anywhere; the weekly report already excludes compliment categories from the published case log. A guardrail refusal still wins over a compliment.

An order-detail request with no complaint content (client Q40a) is refused as `refused` with `guardrail.code = NON_COMPLAINT_LOOKUP` and pointed at the order system, citing the pinned client rule (`client:Q40`). Uncertain inputs — e.g. "has my order 20095 arrived?", which names an order without lookup words — may be classified by an optional LLM intent gate; the refusal fires only on an explicit ENQUIRY verdict, and the gate fails open when the model is unavailable or undecided.

Paste hygiene (issue #49): a box holding two or more emails (two or more `Date:`/`From:` header lines) is never mixed into one complaint. The API returns `ambiguous` with "This box holds N emails from M senders (dates). Please triage one email at a time." before any order lookup, with no candidates, order details or evidence cards. A later message with a single email is triaged fresh with its own date. When one email legitimately names several orders, the clarification names them: "This email names 2 orders: 30561, 23217. Which order is relevant?"

Resolution Guide v2 wrong-address rule: when the POD photo and the order record agree, the recommendation is `Reject` at agent level, shown next to the block warning. When the client's case log records a different handling for that order, the API adds a `resolution` conflict with both citations and asks the team to confirm which to follow; it never silently picks one.

### HTTP-02 — follow up or clarify

At least one of `message` or `selected_candidate` is required. If both are supplied, the candidate selects context and the message is evaluated within it; conflicting instructions require clarification. The server validates candidate eligibility against the session and source dates rather than trusting the browser.

```json
{"selected_candidate":{"system_version":"v1","order_id":99999}}
```

```json
{"message":"What evidence supports that recommendation?"}
```

Keep the session ID, append the turn, preserve evidence/conflicts and re-run only the tools needed for the question. Follow-ups do not create additional complaints. Missing policy, missing evidence and out-of-scope requests remain explicit outcomes.

### HTTP-03 — recover a session

Return the last saved result, workflow state and sanitised message history; preserve candidate choices, citations and limitations. `messages` contains `{role: "user" | "assistant", text: string}` records, with optional timestamps. Recovery itself does not repeat model calls or ingestion. Unknown sessions return `404 SESSION_NOT_FOUND`. Sessions saved before the complaint-date check return `409 SESSION_RESTART_REQUIRED` on recovery and follow-up. Submit the original complaint again to establish its date.

The browser remembers only the last session ID in `localStorage`. Backend state survives a process restart in the implemented SQLite store; the mock's `sessionStorage` is not evidence of server persistence. Sessions remain isolated, concurrent updates use compare-and-swap, and recovery preserves saved source fingerprints. Candidate selection revalidates the structured source version and returns `409 SOURCE_CHANGED` if it no longer agrees with the saved context.

### HTTP-04 / HTTP-05 — weekly reporting

The current UI chooses the last entry from HTTP-04 and then calls HTTP-05. Return `weeks: []` when the published dataset has no available weeks; the UI must show no data without requesting `week_start=null`.

```json
{"weeks":["2026-05-18","2026-05-25"],"timezone":"Asia/Singapore","synthetic":false}
```

The week is Monday–Sunday SGT by complaint Date Opened, per B's confirmed definitions (client Q03/Q23). Derive totals from published canonical cases and the driver/zone views, retaining unknown attribution and duplicate exclusions; do not substitute email counts. A valid covered week with zero complaints returns zero complaint counts; a week outside published coverage returns `404 NO_DATA`. Unavailable calculations return explicit limitations and nullable metrics, not invented zeros.

### HTTP-06 — health/readiness

Fields: `request_id`, `status` (`ok`, `degraded`, `failed`), safe dependency states and per-feature availability for `triage`, `weekly`, `sessions` and semantic retrieval. A disabled optional semantic index is distinct from a failed dependency. Use `200` for healthy/degraded service with usable features and `503` when the application cannot serve its core features; never expose credentials, raw database exceptions or client records.

Health currently exposes per-feature flags: sessions are available; triage and weekly reflect whether the structured provider and reporting source are configured, and semantic retrieval reflects whether the search index loads and can be queried (a local index, or a paid-model index with the key set). This configuration signal is not a live dependency probe or proof of completed resolution assessment. Health checks must not pay for image extraction, embeddings or answer generation.

## 3. Shared response contracts

### 3.1 ComplaintResult

Keep fields stable for the existing renderer: absent objects are `null`, collections are `[]`. Unless noted otherwise, the fields below apply to complaint and follow-up results; recovery adds saved messages.

| Field | Shape / meaning |
|---|---|
| `request_id`, `session_id`, `status` | Trace ID, conversation ID and domain outcome. Session ID may be null if processing is refused/fails before allocation. |
| `complaint` | `{category, claims: string[], citations: integer[]}`; claims remain attributed statements. |
| `order` | Nullable `{system_version, order_id, customer, postal_code, zone, driver_code, created, promised_date, citations}`; customer contains the SQL-sourced name when present; postal code contains the SQL-sourced value only when it is six ASCII digits; `created` is the SQL order date. These fields are returned only for a verified order and saved for session recovery; the full values are excluded from candidate cards and model/embedding inputs. |
| `candidates` | `{system_version, order_id, created, status, zone, postal_code, evidence_for, citations}[]`; customer is withheld; a valid six-digit postal code is masked to its first two digits followed by four asterisks, and zone is derived from the reviewed address-town mapping. Unknown values are null. |
| `clarification` | Nullable `{question, hint}`; no arbitrary candidate selection. |
| `evidence` | `{key, title, status, summary, facts: [string, string][], citations}[]`; keys include `delivery`, `pod`, `gps`, `rate`, `policy`. |
| GPS evidence fields | Optional `gps: {t: string, dist: number}[]`, `deliveredAt`, `note`; proposed `dist` is metres and display times are SGT under the client-authorised conversion plus +8 h shift (Q09). Keep raw epoch, normalisation and source lines in tool provenance. Confirm distance derivation before plotting. |
| `conflicts` | `{field, values: {value, source, citation}[], note}[]`; show both cited observations, without silently picking one. |
| `recommendation` | Nullable `{action, amount_sgd, summary, rationale, approval_required, approver, citations}`. Action: `Refund`, `Re-deliver`, `Reject`, `Apology only`, `Compensate`. Escalation is descriptive; no execution endpoint. |
| `referral` | Nullable `{summary, citations}` for a cited customer-service trace referral. |
| `abstention`, `guardrail` | Nullable `{reason}` and `{code, pii_masked: string[]}`; distinguish insufficient evidence from deterministic refusal. |
| `follow_up_answer`, `limitations` | Nullable answer text and `string[]` limitations. |
| `citations` | Numbered source records defined below; every referenced number must exist. |
| `error` | Nullable `{code, message, retryable}`. Required non-null for a body-level `failed` outcome; this field extends the original UI draft. |
| `recovered`, `messages` | Recovery flag; `messages` is added on session recovery. |

`recommendation` is null for ambiguous, refused, not-found or failed cases, and whenever policy/evidence cannot support an action. A `partial` result may recommend only what the available evidence safely supports. Never turn an unverified claim, calculated charge or uncertain signature into an established fact.

### 3.2 Status and error handling

HTTP status describes request handling; body `status` describes the complaint outcome. The HTTP error mapping below extends the draft consumer contract and is implemented.

| Domain status | Meaning / UI treatment |
|---|---|
| `found` | Sufficient cited evidence for the displayed result. |
| `ambiguous` | Multiple eligible identities/interpretations; show candidates and clarification. |
| `partial` | Useful evidence with a source failure, uncertainty or conflict; disclose limitations. |
| `not_found` | Search completed but relevant evidence/identity is unavailable; abstain honestly. |
| `refused` | Deterministic policy/input refusal; avoid unnecessary model calls. |
| `failed` | Dependency/processing failure; enter the error flow and respect `error.retryable`. |

| HTTP status | Use / example code |
|---|---|
| `200` | Completed domain result, including ambiguity, missing evidence and refusals. A `failed` body is also allowed by the existing draft but must not be treated as normal success. |
| `422` | Invalid request fields, blank input or malformed date/identity: `VALIDATION_ERROR`. |
| `404` | Missing session or reporting coverage: `SESSION_NOT_FOUND`, `NO_DATA`. |
| `409` | Existing-session resubmission/concurrent turn: `SESSION_CONFLICT`; changed source context: `SOURCE_CHANGED`. |
| `503` | Required dependency unavailable: `DEPENDENCY_UNAVAILABLE`. |
| `504` | Server-side dependency deadline exceeded: `DEPENDENCY_TIMEOUT`. |
| `500` | Unexpected server failure: `INTERNAL_ERROR`; safe message, no raw exception. |

```json
{"request_id":"req-example-001","error":{"code":"DEPENDENCY_UNAVAILABLE","message":"Delivery records could not be checked. Please retry.","retryable":true}}
```

The current client aborts after 45 seconds and creates local `TIMEOUT` or `NETWORK` errors without an HTTP response. Align server/tool budgets with that deadline; the existing offline vision client's longer timeout is not the live-request budget. Bound retries and retry only eligible failures; final limits, input-size limits and POST retry deduplication/idempotency remain implementation decisions. A browser timeout does not prove the server stopped or that a repeated model call is free.

The complaint/session increment uses a five-second per-call timeout by default (configurable up to 15 seconds), at most two external tool stages per request, and four bounded worker slots per app. A timed-out call retains its slot until the provider finishes; providers must enforce their own I/O deadline. The service performs no automatic retries or model calls. Follow-ups are limited to 10,000 characters. POST deduplication remains pending, so do not automatically replay submissions after a network timeout.

### 3.3 Citation

Public shape: `{n, source_id, type, ref, locator, record_key, label?}`. `n` is the per-response display number; `type` is `sql`, `tabular`, `image`, `document` or `log`. `record_key` is nullable and source-specific: unresolved email keys can contain `order_numbers`, while resolved order keys use `system_version`/`order_id`.

| Source | Locator / verification rule |
|---|---|
| SQL | Table plus composite order/delivery/driver key; preserve query/batch provenance. |
| Email | `body:char:<start>-<end>` into the original parsed body; check the original span before masking the display text. |
| Guide | `sheet:Resolution Guide\|row:<n>`; preserve guide version and client authority. Use full rule fields, not only truncated search snippets. |
| POD | Original image plus `field:<name>`; retain raw observation, confidence, extraction version and SQL comparisons. |
| Rate | Original card plus `row:<zone>/col:<band>` and applicability authority. |
| GPS / case workbook | Original file plus line or sheet/row; retain raw/normalised timestamp and transformation references. |

The UI renderer displays source-specific record keys without printing undefined values, and cited images open from the Sources list through `/api/images/{ref}?session_id=…`, which only serves images the saved session actually cites under a contained root. Do not treat `ref` as a browser URL or expose arbitrary filesystem paths.

### 3.4 WeeklyResult

| Field | Required content |
|---|---|
| `period` | `{week_start, week_end, timezone}`. |
| `definitions` | `[label, explanation][]`: week, canonical complaint, deduplication, zone derivation, unknown attribution and guide-gap interpretation. |
| `totals` | `rows_logged`, `complaints`, `duplicates_merged`, `compliments_excluded`, `unknown_zone`, `unknown_driver`, `refunds_sgd`, `vouchers_sgd`, `approvals_needed`, `approvals_missing`, `guide_gaps`, `model_spend_usd`, `model_tokens`, `model_calls`, `model_spend_usd_total`, `model_tokens_total`, `model_calls_total`, `model_spend_batch_usd`, `model_spend_flow_usd`. Unavailable financial/policy metrics are nullable; model spend comes from A's file-backed `spend_log.jsonl` bucketed by the SGT week (not a MySQL input), so an unpublished log stays null; the `_total` keys are cumulative across the whole published log, and the batch/flow keys split it per client requirement into batch ingestion (`extract_images`, `build_index`) and complaint-flow usage (`answer`, query-time embeddings). |
| `by_zone`, `by_driver` | `{zone, complaints}[]`; `{driver_code, complaints, main_zone, top_category}[]`; use stable identities and keep unknown attribution visible. |
| `by_category`, `by_resolution` | `{category, complaints}[]`; `{resolution, cases}[]`. |
| `zone_category` | `{zones, categories, rows: {zone, values: number[]}[]}` with aligned axes. |
| `trend` | `{week_start, total, by_zone}[]`; UI draft requests a 12-week trend, limited to known coverage and with limitations stated. |
| `limitations`, `citations` | Missing-input/calculation notes and verifiable case/SQL/rule lineage. |

Operations zones are North, North-East, East, Central and West, plus Unknown for unresolved attribution. Pricing zones are separate. Compare historical agent resolutions with guide v2; do not change historical actions. Unknown approvals/gaps must remain distinguishable from confirmed compliant/noncompliant outcomes. Nullable metrics, empty lists and insufficient-evidence states are handled by the live weekly page; the synthetic fixture still assumes complete numeric metrics.

## 4. Internal Python tool catalog

These run inside the backend; the callable signatures below come from implemented source.

### 4.1 Existing unstructured tools

| ID | Callable | Input / output and limits | Code status |
|---|---|---|---|
| TOOL-01 | `search.search_emails(query="", order_number=None, *, top_k=5, out_dir=...)` | Keyword/synonym ranking over `emails.jsonl`; optional exact order-number filter. Hits: `text`, `score`, `category`, `is_complaint`, `received_at`, `order_numbers`, citation. Returns original, unmasked snippets. | ✅ Live triage retrieves related emails with verified composite order identity and source locators. Email text remains outside the response and model input. |
| TOOL-02 | `search.search_policy(query="", effective_date=None, *, category=None, top_k=5, out_dir=...)` | `policy_chunks.jsonl` guide hits: `text`, `score`, `heading`, `fields`, `guide_version`, `authority`, citation. Category maps to the rule; the client applies guide v2 to every case, so date is not a historical-version filter. | ✅ Live triage reads A’s cached guide through exact-category lookup, then ranks within the category pool using the query. |
| TOOL-03 | `pod.find_pod(records, source_system, order_id)` | Caller loads published `pod_records.jsonl`; exact system/order lookup returns extracted fields, confidence, flags, source and SQL validation. Never reuse a v1 scan for a v2 order. | ✅ Live triage calls A’s cached POD lookup through TOOL-08. The upstream status and wording gap remains. |
| TOOL-04 | `ratecard.lookup_rate(cards, *, zone, weight_kg, on_date)` | Caller loads `rate_cards.jsonl`; returns base standard price, band, currency, pre-GST flag, mapped price zone, retrospective flag, notes and cell citation. It is not the complete charge/refund calculation. | ✅ Live triage checks the applicable rate-card row against verified order inputs and image lineage. Authorised retrospective lookup respects card expiry. |

Modules are under [`backend/unstructured/`](../../backend/unstructured/README.md). Tools read cached evidence at request time. Free-text search can use A's FAISS index with local embeddings and keyword fallback. The current complaint adapter calls the exact policy category path. Point `out_dir` and loaded records at the published batch.

Existing envelope:

```json
{"ok":true,"status":"not_found","data":[],"sources":[],"error":null}
```

`data` can be an object, list or null depending on the tool; optional `reason` explains an empty outcome. `sources` contains source IDs, while citations live in returned records. Search uses `ok=false` for `failed`; POD/rate helpers currently return `ok=true` even for partial/absent results. Adapters must inspect `status`, extraction outcomes and exceptions rather than treating `ok` as proof of usable evidence.

Search errors include `INDEX_MISSING`, `SOURCE_MISSING`, `EMPTY_SOURCE` or a parser/format error surfaced by the manifest. Missing files, failed extraction, no matching record and no policy rule are different states. In particular, a compliment with no policy rule returns `not_found`; a missing guide/index returns `failed`.

### 4.2 Structured and RAG services

Names/arguments in this table come from the implemented source and can evolve behind the six HTTP contracts. Return cited records or the shared tool envelope, with `ambiguous` supported for unresolved identities/rates.

| ID | Service / inputs | Result / responsibility | Code status |
|---|---|---|---|
| TOOL-05 | `resolve_order(order_number, received_at, system_hint=None, contact_context=None)` | Candidate list or verified composite identity; exclude orders created after the complaint and preserve reasons. Contact/case-log links are evidence, not automatic matches. | ✅ Live MySQL order resolution and candidate revalidation are wired, gated by the complaint date, complaint-record identity and the one-email-per-box paste check. Candidate responses include an operations zone and masked postal code where available. |
| TOOL-06 | `get_delivery_history(system_version, order_id)` | Latest exported attempt with delivery/driver citations; retain the established service name but explicitly state that earlier attempts/counts are unavailable. | ✅ Live triage shows the latest exported MySQL delivery event for the verified composite order. The export covers a single event per order. |
| TOOL-07 | `get_gps_window(driver_id, start_utc, end_utc)` | Cited driver/time pings with raw epoch, normalised time and the client-authorised +8 h alignment (Q09); distance requires a supported location reference. | ✅ Live triage compares same-driver GPS pings under the client-authorised +8 h shift (Q09 — the team's finding, not vendor-confirmed) and cites the source line. The distance timeline requires verified destination coordinates. |
| TOOL-08 | `get_pod(system_version, order_id)` | File-loading/identity adapter over TOOL-03; preserve extraction failure, identity conflicts and source locators. | ✅ Live triage reads cached POD records for the verified order and checks source hashes. |
| TOOL-09 | `get_rate(system_version, order_id, on_date)` | TOOL-04 plus reviewed town/price mapping, standard service, CBD timing, calendar checks, GST and applicable COD fees. Return a calculation breakdown and missing inputs; calculated charges are not verified amounts paid. | ✅ Live calculation covers the base charge, CBD surcharge, GST, holiday checks and the COD handling fee; repeat-attempt counts stay unavailable (client Q04). |
| TOOL-10 | `weekly_complaints(week_start)` | `WeeklyResult` from published canonical cases, member lineage and weekly SQL views. Prepare source-backed guide-gap metrics only where facts permit. | ✅ The live MySQL reader publishes totals, unknown attribution, zone/driver/category/resolution breakdowns, a 12-week trend and money/approval/guide-gap metrics from one read-only snapshot; the live source publishes no numbered citations (the definitions list is the page's provenance). |
| TOOL-11 | `retrieve_evidence(query, category, resolved_order=None)` | Merge exact/category/keyword hits with optional semantic top-k, filtered by source/batch and verified identity. Embeddings use the same model/dimension at index and query time. | ✅ Live triage combines verified cached guide, POD and related email evidence. An available local FAISS index can rank the verified related emails. |
| TOOL-12 | `assess_resolution(case_context, evidence, policy)` | Deterministic policy/charge checks, missing evidence, approval requirement and corporate-month counts; no universal source hierarchy. | ✅ Live rules cover late-delivery apologies/refunds, verified COD overcharge, trace referrals, Wrong-address rejects and the re-deliver/item-missing/damaged guide outcomes, with logged client handling shown beside a disagreeing rule; unsupported cases still abstain. |
| TOOL-13 | `answer_complaint(session_state, evidence, assessment)` | Masked context → answer model → claim/citation/PII checks; emit `ComplaintResult` with limitations or abstention. | 🚧 Saved evidence and decisions provide deterministic follow-up answers. An opt-in model can choose reviewed phrasing using only an approved outcome label. |
| TOOL-14 | Session load/save interface | Persist messages, selected candidates, workflow, evidence/version references, conflicts, recommendations, citations, usage and safe errors; isolate sessions and restore without recomputation. | ✅ Live SQLite session persistence uses compare-and-swap. Recovery returns the saved snapshot without repeating lookups. |

All source joins and arithmetic are Python/SQL operations. Missing GPS distance evidence, approval records, declared value, proof of purchase, photos or prior attempts stay unknown. TOOL-11–13 are callable stages behind the existing API; keep evidence and policy decisions explicit so a future orchestration change can reuse those stages and the same HTTP acceptance cases.

## 5. Offline preparation and provider interfaces

| Interface | Status / input → output |
|---|---|
| Database bootstrap / seeding | ✅ Manual [SQL import](../../database/createdb_seed_sql_data.md) and `case_log_migration.sql` exist. The migration creates the three case tables and two weekly views. |
| Case ingest / transform | ✅ The offline loader and canonicalisation scripts populate `raw_case_log`, `clean_cases` and `clean_case_members`. The workbook hash protects raw rows against duplicate replay. |
| GPS/reference preparation | 🚧 File-backed GPS applies the client-authorised +8 h shift (Q09 — the team's finding, not vendor-confirmed). Rates use the reviewed address mapping and Singapore’s 2025–2026 holiday calendar, while GPS distance still requires destination coordinates. |
| `python -m backend.unstructured.ingest --data <root> --out <dir>` | ✅ Offline ingestion writes `emails.jsonl`, `policy_chunks.jsonl` and `manifest.json` without model calls. Guide discovery uses the selected package’s `tabular/` or `docs/` directory. |
| `python -m backend.unstructured.extract_images --data <root> --out <dir> --sql <dump>` | ✅ Offline image extraction writes `pod_records.jsonl`, `rate_cards.jsonl`, `image_manifest.json` and cache, telemetry and spend records. `--dry-run` is free, and `--limit N` limits POD images while including the rate card unless `--only pod` is set. |
| `python -m backend.unstructured.build_index` | ✅ The [offline FAISS builder](../Archive/Ralph_2026-11-17-vector-index.md) stores the email and guide index with SQLite citation metadata, built with the paid `text-embedding-3-small` by default (local TF-IDF when there is no key). Live triage can use it to rank verified related emails. |
| Batch publication | ⏳ A unified, restart-safe manifest for validated SQL, evidence, references and index versions remains pending. Staged SQL imports and source-specific manifests are documented. |
| Class model provider | ✅ Offline vision and opt-in answer phrasing use the configured server-side provider. Live email ranking uses the search index (paid `text-embedding-3-small` by default, local TF-IDF as the fallback): one 3-second query call per complaint type, only the category phrase is sent, logged as `embed_query`; a failed call keeps the exact email order. It runs only when a related email names V1/V2, and none of the 90 real emails do, so on the real data the live API makes no query calls. |

Image extraction caches by image hash + prompt version + model; unchanged inputs reuse results, and deliberate changed/failed-input reprocessing retains outcomes. Keep a record/manifest entry for every failed input. Vision extraction preserves printed values; code performs normalisation and comparison, without silently overwriting conflicts. No SQL evidence migration is required for the demo.

## 6. Client rules and integration constraints

| Area | Required behaviour |
|---|---|
| Counting / policy | One complaint per case; follow-ups remain in that case; report duplicate incidence. Guide v2 applies across dates and is the authority for comparing historical agent actions. |
| Zones / time | Five address-town operations zones are separate from pricing bands, including special-area prices. GPS is Unix seconds (vendor UTC) and operations timestamps are SGT; comparisons apply the client-authorised extra +8 h shift (Q09 — the team's finding, not vendor-confirmed), which the frontend explainer shows as a note. |
| POD / latest attempt | Look for a matching system/order record in the published evidence. When absent, say **“No POD on file for this order in the supplied dataset.”** Do not imply a scan was checked, substitute another system's image or impose a hard date that rejects a later supplied POD. Earlier attempts are unavailable. |
| Image uncertainty | Filename identity, image identity and approved order link remain separate where they conflict. Preserve COD card/SQL values and their citations. A signature is not recipient identity; an “absent” signature needs the flagged by-eye verification. |
| Rate / charge | April card applies retrospectively to supplied orders with client Q06 authority; upper bounds 3/10/25 kg are inclusive. Nonpositive weight is invalid; over 25 kg needs a manual quote. All exported orders are standard. Derive CBD/07:30–19:00 and public-holiday checks; do not invent prior-attempt counts/fees. |
| Resolution / escalation | Check COD against recorded amounts and handling rules; never refund the claimed amount without checking. Guide amounts/required evidence govern recommendations; refunds over S$50 and corporate 3+ complaints per month require Head of CX involvement. No operational action is executed. |
| Identity / personal data | No NRIC-based verification. Keep credentials server-side, remove prohibited identifiers from new session/log records and mask personal fields before answer/embedding/browser exposure. |
| Traces / spend | Link request/session/tool events with status, latency, model, prompt/index versions, token use, cache state, bounded attempts and safe errors. No raw prompts, queries, images or answers in telemetry. Track cumulative spend without counting cached extraction twice; unknown costs remain unknown. |

### 6.1 Token spend design (budget, logging, display)

The US$50 team-key budget (key sheet, 16 Nov; monitored weekly, HARNESS_CHECKLIST §7) is tracked end
to end. One module owns the model endpoint: `backend/unstructured/llm.py` holds `TEAM_BUDGET_USD`,
`PRICES_USD_PER_MTOK` (OpenAI list prices; image tokens count inside `prompt_tokens`) and
`estimate_cost`, which returns `None` for models without a price on file — unknown costs stay unknown.

**Writers.** Every token-consuming run appends one line to the local, git-ignored
`output/unstructured/spend_log.jsonl` and per-call lines to `telemetry.jsonl`:

| Tool | Emitter | Tokens recorded |
|---|---|---|
| `extract_images` (vision, POD + rate card) | `extract_images.py` → `llm.chat` | per call and per run; cached images are `cache_hits`, free on replay |
| `build_index` (embeddings, `embed_index`) | `build_index.py` → `llm.embed_texts` | per call and per run; the **local TF-IDF embedder is free** (zero tokens, correctly nothing owed) |
| `answer` (phrasing, `CAPSTONE_ANSWER_MODEL`) | `backend/api_service/answer.py::log_spend` | per paid run from the response's `usage`; best-effort, never breaks the answer |
| `guardrail` (LLM intent gate, Q40a) | `backend/api_service/gate.py::enquiry_or_complaint` | per paid run from the response's `usage`; best-effort, never breaks triage |

An optional LLM intent gate (`tool: 'guardrail'`) classifies uncertain non-complaint inputs
(lookups the keyword gate cannot decide, e.g. "has my order 20095 arrived?") when
`CAPSTONE_ANSWER_MODEL` is configured. It sends only privacy-guarded text, fails open — an
unavailable or undecided gate never refuses a possible complaint — and records telemetry and
spend like the other tools.

**Schema contract.** `backend/unstructured/README.md` pins the spend-log keys
(`run_at`, `tool`, `model`, `paid_calls`, `failed_calls`, `cache_hits`, `prompt_tokens`,
`completion_tokens`, `est_cost_usd`); two readers depend on them — `run_log.py` (per-run breakdown)
and `weekly.py::_model_spend` (the weekly screen). Additive fields are safe; renaming a key silently
nulls their output.

**Display.** The weekly insights screen aggregates the log by the same Monday–Sunday SGT week rules
as the complaint counts: `totals.model_spend_usd` / `model_tokens` / `model_calls` for the week plus
`_total` keys across the whole published log, an on-page definition, and a limitation when the log is
unpublished — nulls and real zeros, never invented ones. Per client requirement, the to-date total
covers **both sources and shows them separately**: `model_spend_batch_usd` (batch ingestion:
`extract_images`, `build_index`) and `model_spend_flow_usd` (complaint flow: `answer` phrasing and any
query-time embeddings); unnamed tools count as complaint flow so a logged run is never lost. The tile
leads with the to-date total because the paid runs are dated in development weeks, which sit outside
the case-log timeline the screen covers; tiny-but-real flow costs keep four decimals instead of
rounding to zero. The shared, committed record is `docs/04-Testing_Evals/api_spend.md`; the JSONL log
itself stays local to each laptop.

**Known spend gaps.** Query-time API embeddings (`embed_query`, used only when an API embed model is
adopted under §8) are traced but have no spend entry yet; and cross-owner daily-spend consolidation
remains pending (see the telemetry contract row in `contracts_2026-11-16.md`).

### 6.2 Enquiry gate (client Q40a)

The assistant must not be used as an enquiry system for order or driver information (client Q40a:
*"If someone asks it for an address or a driver without a complaint, it should say no and point them
to our normal order system"*). The gate runs on every fresh submission before any order lookup:

1. **Keyword stage** (`service.lookup_gate`) — deterministic, free, and fail-safe. Decisions are
   ranked by evidential weight: structured claims or complaint vocabulary (late, damaged, missing,
   lost, threw, refund, never arrived …) triage whatever the punctuation; an explicit detail request
   (`address`, `driver`, `status`, `details`, …) refuses; any bare status/location question over an
   order reference (e.g. "Where is my parcel for order 21475?", "Has my order 20978 arrived yet?")
   **refuses deterministically, without a model call**, so the guardrail holds even with no key configured;
   only the unclassified remainder reaches the LLM stage. Client ruling 24 Nov: only complaint
   emails triage; for enquiries, customer agents use the order system.
2. **LLM stage** (`backend/api_service/gate.py::enquiry_or_complaint`, tool `guardrail`) — only on
   the uncertain remainder (e.g. "has my order 29816 arrived?"). One `gpt-4o-mini`-class call,
   temperature 0, `max_tokens` 2, replies exactly `COMPLAINT` or `ENQUIRY`.

Design contract:

- **Fail open, with a deterministic floor.** The LLM stage refuses only on an explicit `ENQUIRY`
  verdict: a missing key, an unconfigured model, a timeout, a non-200 answer or an unreadable verdict
  mean *proceed* — the assistant never refuses a possible complaint because its gate is unavailable.
  The bare-question refusal (above) is keyword-only and does not depend on the model.
- **Privacy.** Only `privacy_guard()`-masked text (phones, NRICs, street addresses, names) leaves the
  machine, capped at 4,000 characters; the verdict token is the only thing that comes back, and it is
  never executed or displayed.
- **Observability.** Each gate call records a `telemetry.jsonl` line (status, latency, token usage,
  cost) and a `spend_log.jsonl` entry under `tool: 'guardrail'` — visible in the weekly "Model spend"
  tile's complaint-flow figure. Logging is best-effort and never breaks triage.
- **Configuration.** The gate is active only when `CAPSTONE_ANSWER_MODEL` is configured; without it
  the keyword stage alone remains in force (the behaviour the test suite asserts — `tests/conftest.py`
  keeps the suite offline by default).
- **Bound.** One attempt, 3 s, 4,000 guarded characters in, 4 KB reply — oversized or slow answers
  mean *undecided*, never refused.

The refusal itself is unchanged: `refused` with `guardrail.code = NON_COMPLAINT_LOOKUP`, the
point-to-the-order-system abstention, and the `client:Q40` citation.

### Known implementation gaps from handoff review

1. **POD status/message:** the HTTP evidence adapter now uses dataset-based absence wording, accepts later matching records and preserves extraction failure. The underlying A helper's fixed migration-date explanation/status mapping still needs its upstream fix.
2. **Masking/paths:** the HTTP adapter now verifies original sources under a configured root and withholds arbitrary free text/known personal fields; cited images are served through `/api/images` under session-scoped checks. Reliable free-text name masking remains pending.
3. **Persistence/API:** the complaint/session routes persist sanitised state in SQLite with correlated request/tool logs; recovery reads the saved snapshot without rerunning tools and is verified on live data. Durable cross-owner telemetry/spend consolidation and POST deduplication after a network timeout remain pending.

## 7. Frontend integration and acceptance

| API state | Demo profile | Live profile |
|---|---|---|
| Feature endpoint unconfigured | Synthetic fixture with prominent **Demo Data** label. | Block that call; show **Not connected**. |
| Configured API succeeds | Real response; label source accurately. | Real response; optional **Live** label. |
| Configured API fails | Error state; no fixture fallback. | Error state; no fixture fallback. |
| API succeeds with no records | **No data found**; no fixture fallback. | **No data found**; no fixture fallback. |

Apply this per feature, preserve usable features when another fails, and clear or visibly distinguish stale results. An empty base URL can mean same-origin `/api` calls, not an unconfigured endpoint. The demo/live profiles are implemented (`dev:demo`/`dev:live`, `build:demo`/`build:live` with `.env.demo`/`.env.live`, and per-feature `VITE_API_FEATURES`); restart or rebuild after configuration changes. Demo permits fixtures for unconfigured features; it does not force fixtures when a real endpoint is configured.

- HTTP 200 + `status: failed` enters the error flow, preserving `error.retryable`; offer Retry only when allowed. A weeks-list failure retries that initial list→selected-week sequence, while a selected-week failure retries its valid date.
- Preserve the triage form, ambiguity, conflicts, approval flag, refusal, unavailable-source, follow-up and recovery journeys. Weekly fields support the existing KPI tiles, zone trends, driver rankings, zone/category matrix, resolution mix, filters and accessible table equivalents. The explainer screen is static; no extra endpoint is required.
- Verify mixed feature availability, source labels, same-origin calls, nullable metrics, source-specific citation keys, empty lists, HTTP/body failures and both retry paths. Run lint and both demo/live builds; D's 21–22 Nov live-UI runs establish the live integration recorded so far.
- Release checks cover at least 20 eval questions, at least two refusals and five kill-shot phrasings; preserve and consolidate existing component/journey cases. Test fresh setup, identical/overlapping/new batches, malformed data, interrupted publication, source/rate boundaries, citation support, a killed dependency and real backend restart recovery. Record PASS/FAIL/PENDING explicitly; reported historical 12/18-case runs are not a new integrated pass.

## 8. Contract decisions still to confirm

| Decision | Proposed position / remaining agreement |
|---|---|
| HTTP contract freeze | Six client paths remain the contract; FastAPI and complaint/session schemas, limits and error mappings are implemented. Weekly routes are implemented and use B's confirmed definitions (issue #73, [PR #75](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/75)); obtain consumer agreement on the recorded implementation decisions. |
| Reporting definitions | Mon–Sun SGT by Date Opened, canonical-case matching under `client-dedup-v1`, guide-gap/approval definitions and nullable metric handling are applied; unresolved attribution and client-dependent rules remain explicit. |
| Session/retry semantics | SQLite isolation, conflict responses, existing-session submit rejection and source-version selection checks are implemented. Retention, future access controls and POST deduplication after a timeout remain open. |
| Readiness / source selection | Per-feature configuration and the reviewed demo/live matrix are implemented; confirm whether optional health capability fields remain needed. |
| Evidence viewing | On-page locators plus the session-scoped `/api/images` viewer are implemented for cited images; confirm whether further original-evidence viewing is needed for the demo. |
| Semantic retrieval | Confirm permitted embedding capability/model, versions, relevance benefit, failure policy and publish/rebuild procedure; lexical retrieval remains available. |

## 9. Sources and handoff review

Read with the [overall architecture](architecture_overall_v1.0.md), [release draw.io design](merlion-express-technical-architecture_v1.1.drawio.svg), [frontend contract draft](frontend-ui-contract-draft.md), [technical contracts](contracts_2026-11-16.md), [database design](database-design_2026-11-16.md) and [hosting scope](hosting-options.md). Current function signatures were cross-checked against the frontend client and unstructured backend source.

The 17 Nov guide/client-answer handoff supersedes the 16 Nov missing-guide, ambiguous 3/10 kg and unavailable pre-April-rate descriptions. The current release design supersedes the early instruction to move all POD/rate evidence into SQL; the API/mock handoff supersedes the global fixture-selection behaviour. Review findings remain fixes to implement, not claims that they have landed.

*17 Nov (later): the separate handoff-coverage review file was removed from `05-Reviews` by team decision; its coverage outcomes live in the linked 17 Nov handoffs and this catalog's "Known implementation gaps" section instead.*
