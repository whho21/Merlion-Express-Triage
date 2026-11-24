# API spend log

Team key budget: **US$50 for the whole project** (team key sheet, 16 Nov; spend monitored weekly; HARNESS_CHECKLIST §7).
Costs below are **estimates** from the token counts the API returns × OpenAI list prices
(`backend/unstructured/llm.py`, `PRICES_USD_PER_MTOK`). The provider's usage page is the source of truth.
Each A run also appends a line to `output/unstructured/spend_log.jsonl` (local) and per-call lines to `telemetry.jsonl`.

| Date (SGT) | Who | What | Model | Paid calls | Tokens in / out | Est. US$ | Running total US$ | Budget used |
|---|---|---|---|---:|---:|---:|---:|---:|
| 2026-11-16 | Ralph (A) | Smoke test: 2 POD cards + rate card | gpt-4o-mini | 3 | 77,109 / 649 | 0.0120 | 0.0120 | 0.02% |
| 2026-11-16 | Ralph (A) | Full run: remaining 78 POD cards (3 from cache) | gpt-4o-mini | 78 | 2,006,004 / 9,556 | 0.3066 | 0.3186 | 0.64% |
| 2026-11-16 | Ralph (A) | Rebuild records after two rule fixes (all 81 from cache) | gpt-4o-mini | 0 | 0 / 0 | 0.0000 | 0.3186 | 0.64% |
| 2026-11-17 | Ralph (A) | Vector index build — **refused: HTTP 429 `credit_balance_exhausted`** (also on gpt-4o-mini) | text-embedding-3-small | 0 | 0 / 0 | 0.0000 | 0.3186 | 0.64% |
| 2026-11-17 | Ralph (A) | Vector index built with **local** embeddings instead (numpy, offline) | local-tfidf-chargram-v1 | 0 | 0 / 0 | 0.0000 | 0.3186 | 0.64% |
| 2026-11-22 | John (C) | Credit probe: 1-token chat completion — **HTTP 200, key works again** | gpt-4o-mini | 1 | 8 / 1 | 0.0000 | 0.3186 | 0.64% |
| 2026-11-23 | Ralph (A) | Live app check after PR 99/100: 5 intent-gate + 3 answer calls (before the 9 PM baseline) | gpt-4o-mini | 8 | 462 / 13 | 0.0001 | 0.3187 | 0.64% |
| 2026-11-24 | Ralph (A) | Answer phrasing during the trap tests (21 follow-up questions) | gpt-4o-mini | 21 | 507 / 21 | 0.0001 | 0.3188 | 0.64% |
| 2026-11-24 | Ralph (A) | **Vector index rebuilt with the cloud model** (team decision: search runs online); 101 of 102 chunks sent | text-embedding-3-small | 1 | 3,830 / 0 | 0.0001 | 0.3188 | 0.64% |
| 2026-11-24 | Ralph (A) | Search queries to the paid model (`embed_query`): A evals, ranking check on 90 emails, manual search checks | text-embedding-3-small | 23 | 87 / 0 | 0.0000 | 0.3188 | 0.64% |

**New baseline from 23 Nov, 9 PM SGT** (John, after Leonard's 23 Nov email). Since then, Ralph's laptop: **US$0.00016**
(4,445 tokens): answers US$0.000084, cloud index build US$0.000077, live search 87 tokens (under US$0.00001; each
call rounds to 0.000000 in the log, the tokens are still counted). Shared as
`spend_log_RalphA_since_23Nov_9pm.jsonl` (no customer data: date, tool, model, calls, tokens, cost only).

**Check against Leonard's dashboard (US$0.0001 on the team key, 23 Nov 7:40 PM):** this laptop's 23 Nov calls before
then are US$0.000075, plus small tests on other laptops, so the per-token prices match. The 16 Nov photo run
(US$0.3186) does not appear on his dashboard: either it was billed to another key or the usage was reset when the
course fixed the credit. Next: ask Leonard for a per-day breakdown (Jeffrey's suggestion). Known gap: `answer` lines log `paid_calls: 0`
(`answer.log_spend` has no `paid_call` count), so the call count, not the cost, is low for answer calls.

**17 Nov: the team key reports no credit remaining for every model.** A's own spend is US$0.32, so this was not
A's runs. To raise with John/Leonard; all paid work (A's vector index, C's agent) is blocked until credit is restored. **Update 22 Nov: a 1-token probe returned HTTP 200 — credit is restored.** Paid calls work again; keep adding rows here.

**A total so far: about US$0.32 of US$50 (0.64%).** All 80 POD cards and the rate card are read and cached;
re-reading them costs nothing unless the prompt or model changes.

**Checked against budget, 22 Nov (Checkpoint 2):** US$0.3186 recorded of US$50 (0.64%). A's paid photo reads are
the only paid runs in this ledger. `A_run_log.md` gives the same total; it must be built on A's laptop, because the
spend log it reads is local to each laptop. The answer phrasing in the API (`CAPSTONE_ANSWER_MODEL`) also writes to
the local spend log from 22 Nov; add a row here for any paid answer runs.

Notes:
- One POD card costs about 25,700 input tokens on gpt-4o-mini (images are billed as many tokens on this model),
  so about US$0.004 per card. Re-running is free: answers are cached by image + prompt version + model.
- Other members: add a row per paid run, or point to your own log, so the Captain can total it weekly.
