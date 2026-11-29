# Session state — weekend sprint 22–23 Nov 2026 (John/C)

Snapshot of everything decided, merged and pending as of **Mon 23 Nov 2026, SGT**.
Repo state: `main` == `instructor/main` @ `96faa15`, working tree clean.
Per-laptop artifacts (`output/unstructured/telemetry.jsonl`, `spend_log.jsonl`) are **local and git-ignored** — see "Usage logs" below.

## Merged into main this weekend

| PR | Content |
|---|---|
| **#99** | Weekly **Model spend** tile: `totals.model_spend_usd/_total`, `model_tokens`, `model_calls`, `model_spend_batch_usd`, `model_spend_flow_usd`, aggregated from the file-backed `spend_log.jsonl` by SGT Mon–Sun week rules; unpublished log → nulls + limitation (never zeros/503); `WeeklyPage` KPI leads with the to-date total (paid runs sit in dev weeks, outside the case-log timeline), tokens formatted in millions |
| **#100** | **LLM intent gate** (client Q40a): tri-state keyword gate (`service.lookup_gate`: refuse/proceed/uncertain) + optional LLM stage (`backend/api_service/gate.py::enquiry_or_complaint`, tool `guardrail`) that refuses only an explicit ENQUIRY verdict on `privacy_guard()`-masked text, fail-open on any uncertainty; `client_rules.xlsx` tracked as code (rules pinned by ID + verbatim answer + file hash); `.env.example` ships `CAPSTONE_ANSWER_MODEL=gpt-4o-mini`; `scripts/start.sh` env-consistency check (every active `.env.example` key must exist active in `.env`) + preflight prints the model-call mode; `answer.log_spend` now counts paid calls (fixed: Counter was missing `paid_call` → the calls figure never moved); backend/README documents the env key + startup rule |

Earlier merged (same weekend): #53–#57 (issues #45–#49: date cutoff, identity confirmation, compliments, paste hygiene, conflicts/Wrong-address resolution, order date on the card), api-catalog **v1.2** (§0 version history, §6.1 token-spend design, §6.2 enquiry gate; v1.1 archived), tasklist/status refreshes, clarification-log owner/source traceability.

## Standing decisions and contracts

1. **Client rules** live in `backend/api_service/client_rules.xlsx` + pinned answers in `client_rules.py` (Q14 refunds/receipt/GST, Q16 approvals + corporate 3+/month, Q17 in-transit trace, Q29 delivered-but-never-arrived trace). The clarifications log (`docs/00-Biz_Requirements/client_qa_v03_draft1.xlsx`) is the process record — never read by code.
2. **Usage logs stay per laptop** (git-ignored under `output/*`); the committed team record is `docs/04-Testing_Evals/api_spend.md` — each member adds rows per paid run; captain totals weekly. Schema contract (keys the readers depend on) is pinned in `backend/unstructured/README.md`.
3. **Spend design**: catalog v1.2 §6.1 — budget US$50 (`TEAM_BUDGET_USD`), prices `PRICES_USD_PER_MTOK`, three writers (extract_images, build_index, answer) + guardrail; batch-ingestion vs complaint-flow split shown on the tile; tiny-but-real flow costs keep 4 decimals.
4. **Enquiry gate**: catalog v1.2 §6.2 — refuse only on explicit ENQUIRY; fail-open always; masked text only; `conftest.py` keeps the test suite offline unless a test opts in.

## Seeded demo data (local, John's laptop)

- `spend_log.jsonl`: 66 entries — api_spend.md ledger rows (batch ingestion 16–17 Nov, $0.3186) + 60 complaint-flow answer rows (17–22 Nov, 10/day, ~$0.000008 each). To date: **$0.3191 / 2,096,101 tokens / 144 calls** (call count grows live with answer/gate calls now that `paid_call` is counted).
- `telemetry.jsonl`: 564 lines — one simulated day derived from the real 90-email package (50 emails: 9 auto-selected × 4 events, 29 ambiguous × 2, 12 clarifications × 0) copied over 17–22 Nov. Original real log backed up as `telemetry.jsonl.bak`.

## Known gaps / pending (catalog v1.2 §8 + §6.1)

- `embed_query` (query-time API embeddings) traced but **not spend-recorded** — pending the §8 embedding decision (local TF-IDF is the current default; `faiss-cpu` not installed on John's laptop — semantic ranking off, `semantic_retrieval: false`).
- Corporate 3+/month escalation needs `clean_cases.review_flags.corporate_account` populated (currently all NULL — B's linking).
- Guide-rule engine covers late/trace/Wrong-address only; other categories abstain honestly.
- POST dedup, session retention, daily-spend consolidation: pending (§8).
- **Teammates**: pull `main`; add `CAPSTONE_ANSWER_MODEL` to their `.env` if they want the gate/answer calls; note re-running ingestion on a fresh checkout re-bills ~$0.32 (vision cache is per laptop); SSL: macOS framework Python needs `Install Certificates.command` for the endpoint.

## Next

Demo **Fri 27 Nov 09:00–13:00** (NTU@one-north SR90): 5-min pitch, live demo, Q&A. Refresh the two usage-log snapshots on the demo laptop right before presenting if the spend figures should include the latest runs.
