# Complaint and answer flow

- **Updated:** 22 Nov 2026 (SGT). Source of truth: the implemented backend (`backend/api_service/`).
- **Diagram:** [complaint-flow.drawio.svg](./complaint-flow.drawio.svg) (sequence, participants: CS Agent → React triage page → FastAPI routes → email parser → SQL provider → case log → evidence service → GPS lookup → SQLite session store).

The triage assistant turns one pasted complaint email into a cited, recommendation-only outcome. Every fact is retrieved at question time through explicit Python services; nothing is pre-computed into the answer.

## Sequence Diagram

![complaint-flow.drawio.png](../assets/complaint-flow.drawio.png)

## Flow (matches the numbered diagram)

1. **Paste + submit (1–2).** The agent pastes the complaint email on `#/triage`; the UI sends `POST /api/complaints` with `email_text` and an optional `session_id` (`email_date` may be supplied when headers are absent).
2. **Guard + parse (3).** The FastAPI route runs deterministic input guards and parsing before any lookup: refusal guards (`POLICY_OVERRIDE_ATTEMPT`, NRIC, self-approval), the one-email-per-box paste rule (Q49), the email `Date:` header → Singapore cutoff date (Q44), category classification, structured claim extraction with body locators (Q12), and corporate-account detection (Q16).
3. **Refuse · clarify · acknowledge (4–5).** Alternatives before any lookup: refusals and compliments are answered without touching the database; a pasted box with several emails is clarified ("triage one email at a time"); a missing order reference is saved as a clarification ("What is the order number?") with no provider call.
4. **Resolve the order (6–7).** With an order reference, the SQL provider looks up `orders` for date-eligible candidates; the shared number 29816-style cases return both v1 and v2 candidates (Q12 identity rule).
5. **Candidate selection (8–11).** Several candidates → ambiguous with candidate cards (masked postal, created date, days-before hint); the agent picks one via `POST /api/sessions/{id}/messages`, and the selection is **revalidated server-side** against the session and source dates (never trusted from the browser).
6. **Corroborate the customer (12–13).** The complaint record's customer is compared with the order's customer (names withheld, Q45); a mismatch keeps the result ambiguous and asks "Does this order match the complaint?" before any customer details are shown.
7. **Gather cited evidence (14–18, parallel).** Evidence services run as callable stages: latest delivery event + driver (SQL `deliveries`/`drivers`, single event per order, Q04), same-driver GPS pings under the client-authorised +8 h alignment (Q09), cached POD/rate-card lookups with SQL validation, the exact guide rule for the category (Q02), related emails, and — for corporate accounts — logged monthly history (Q16) and logged resolutions (Q46).
8. **Assess policy (assessment stage).** Deterministic code rules, never the model: late delivery → apology/refund (Q14) against the promised date; delivered-but-never-came → trace referral (Q17/Q29); COD overcharge → verified-difference refund or CS referral (Q10/Q20); wrong address with matching POD → Reject beside the block conflict (Q40); re-deliver / item-missing / damaged guide outcomes; refunds above S$50 and corporate 3+/month require Head of CX approval. Source disagreements are published as `conflicts` with both citations — never silently resolved.
9. **Answer stage.** Follow-up text is answered from the already-cited saved evidence without re-running tools; an opt-in model can draft phrasing only from the approved outcome label, validated for claim support, citations and PII before it is returned (`backend/api_service/answer.py`, spend logged locally).
10. **Persist + respond (19–20).** The completed turn is saved to SQLite (compare-and-swap, original email text never stored — safe turn markers instead) and the `ComplaintResult` returns recommendation / referral / abstention with numbered citations and limitations.
11. **Follow-up (21–23).** Further questions reuse the saved session through `POST /api/sessions/{id}/messages`; recovery after a backend restart replays the saved snapshot with zero provider calls (`GET /api/sessions/{id}`); stale candidates return `409 SOURCE_CHANGED`.

## Guarantees carried by the flow

- **Citations are checked, not decorative:** every referenced number must exist, originals are verified against source hashes/locators, and unsupported recommendations stay `null`.
- **Honest degradation:** unavailable sources produce `not_found`/`partial` cards and limitations, never invented values; a dependency failure keeps other features usable and respects `error.retryable`.
- **Verification:** the flow is covered by the 26-case golden set (`evals/golden_cases.md`, groups 1–5) and D's live run records (21–22 Nov) in `docs/04-Testing_Evals/`.
- The same case log feeds [weekly insights](design_weekly_flow.md) through separate views — a pasted triage email is never counted there.
