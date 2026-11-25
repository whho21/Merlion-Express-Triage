# backend/unstructured — Developer A

Emails, the Resolution Guide (policy), proof-of-delivery (POD) cards and rate cards → cited records and search
tools for B and C. Standard library only (any Python 3.9+), so nothing to install.

**Records are unmasked on purpose** (John, 16 Nov): A extracts everything; B/C/D hide personal data before the AI
model or a customer sees it. `masking.py` is a ready helper they can reuse. Outputs live in `output/unstructured/`
(git-ignored — they hold real personal data; never commit or copy them elsewhere).

## Run (from the repo root)

Package folder: `data/team2_merlion_express_package/` (plan v0.5) or `data/` — whichever exists; `--data` overrides.
Copy the client's `CS_case_log_Oct25-Jun26.xlsx` (Q01 reply, 16 Nov) into its `tabular/` folder for the guide.

```bash
python -m backend.unstructured.ingest                         # emails + policy -> emails.jsonl, policy_chunks.jsonl, manifest.json (free)
python -m backend.unstructured.extract_images --dry-run       # free: how many images would be sent to the model
python -m backend.unstructured.extract_images --limit 2       # paid smoke test (2 POD cards + the rate card)
python -m backend.unstructured.extract_images                 # paid: every image not already cached
pip install -r backend/unstructured/requirements.txt          # optional: faiss-cpu + numpy for vector search
python -m backend.unstructured.build_index                    # vector index (SQLite + FAISS); paid model, ~US$0.0001 per full build
python -m backend.unstructured.evals                          # A's 21 eval cases: PASS / FAIL / PENDING
python -m backend.unstructured.ask                            # type a question, see the rule + emails and the search method
python -m backend.unstructured.run_log                        # rewrite the run log page (no customer data), free
python -m unittest discover -s backend/unstructured/tests -t .   # 131 unit tests, synthetic data, no network
```

## Run log: how each file was made

**[docs/04-Testing_Evals/A_run_log.md](../../docs/04-Testing_Evals/A_run_log.md)** shows, for every output file, the
command that made it, what it was made from, the model or parser version, when it was last made, the result
counts, the checks (photos vs the database: 80 of 80) and the cost, plus every AI run and a summary of tool calls.
It has **no customer data**: `run_log.py` copies only counts, dates, versions, statuses, error codes, tokens and
costs from the local logs, then refuses to write the page if it finds an email address or phone-like number.
Every word it copies must be a label A's code itself writes (tools, models, versions, statuses, categories, flags,
codes: the `KNOWN_*` lists in `run_log.py`); anything else shows as `other`, a missing or bad date as `unknown`,
and a non-number count as `—`, so a broken log can neither put a name on the page nor stop the page being built.
Add a label to its `KNOWN_*` list when the code starts writing a new one.
The raw logs (`manifest.json`, `image_manifest.json`, `spend_log.jsonl`, `telemetry.jsonl`) stay in
`output/unstructured/`, which git ignores.

The image run needs the **team** key: `OPENAI_API_KEY=` in this repo's own `.env` (from the team's NTULearn item).
It never reads a `.env` in a parent folder, so the class key is never spent by accident. Optional settings:
`A_VISION_MODEL` (default `gpt-4o-mini`), `OPENAI_BASE_URL`. Every run appends its estimated cost to
`output/unstructured/spend_log.jsonl` and prints the running total against the US$50 team budget; the shared
record is `docs/04-Testing_Evals/api_spend.md`. First full run (16 Nov): 81 images, about US$0.32.

### `spend_log.jsonl` schema contract (two dependent readers)

Every appended line carries `run_at`, `tool`, `model`, `paid_calls`, `failed_calls`, `cache_hits`,
`prompt_tokens`, `completion_tokens`, `est_cost_usd`. Two readers outside this package depend on those
exact keys — **renaming or dropping any of them silently breaks their output** (they skip unknown
shapes rather than guess):

- `run_log.py` (this package): per-run AI-spend section of the run log.
- `backend/api_service/weekly.py` (`_model_spend`): the weekly insights screen's "Model spend" tile,
  which buckets lines by the SGT calendar week of `run_at`. It reads the published default location
  (`output/unstructured/spend_log.jsonl`); a run with a custom `--out` writes somewhere the weekly
  reader will not see, so keep publishing to the default path (or update both readers together).
- Additive fields are safe; the `answer` tool (`backend/api_service/answer.py`) appends to the same
  log with the same schema.

## Files

| File | What it does |
|---|---|
| `emails.py` | Keeps sender, recipient, subject and body as written; 7 categories (+ `unclassified`); order numbers, driver codes, corporate account and customer claims, each with a `body:char:<a>-<b>` locator. |
| `policy.py` | Reads the "Resolution Guide" tab of the client's workbook (v2, 9 rules + 3 notes), one chunk per row cited `sheet:…|row:<n>`, tagged with the email categories it covers. Also `.md`/`.txt`/`.csv`. No guide → `SOURCE_MISSING`. |
| `xlsx.py` | Standard-library `.xlsx` cell reader (no new dependency). |
| `paths.py` | Finds the package folder and writes repo-relative source refs. |
| `ingest.py` | Runs both; writes outputs + a per-file manifest; prints counts only. |
| `llm.py` | Calls the class endpoint (vision JSON answers and batched embeddings): 3 bounded retries, one telemetry line per call with tokens and cost (no content). |
| `cache.py` | Caches each answer by image hash + prompt version + model, so reruns cost nothing (task 6). |
| `sqlref.py` | Read-only reference from the SQL dump to validate POD cards (B still owns the database). |
| `pod.py` | POD prompt, normalisation (day-first dates, look-alike fixes, receiver kind), confidence, SQL validation, flags, `find_pod`. |
| `conflicts.py` | Issue #46: warnings when sources disagree. `claims_from_email(text)` reads the customer's block claims; `find_conflicts(pod_record, claims)` compares them with the POD card and the order record (block, cash on delivery); `number_conflicts()` returns the app's `Conflict` shape plus citations. Block numbers and amounts only. |
| `ratecard.py` | Rate-card prompt and parsing (bands, prices, surcharges, notes) and `lookup_rate` with the client's rules: April card applied retrospectively (Q06), upper limit inclusive (Q07), standard only (Q08), ops zone → price row (Q03). |
| `extract_images.py` | Runs POD + rate-card extraction with cache, manifest, telemetry and SQL validation. |
| `search.py` | `search_emails(query, order_number=None, *, mode)` and `search_policy(query="", effective_date=None, *, category=None, mode)` for C, with exact citations. `mode="hybrid"` (default) fuses keyword + vector ranks; falls back to keyword (labelled in `retrieval`) if the index or endpoint is unavailable. |
| `vector_index.py` | SQLite (chunks, citations, embedding cache) + FAISS (vectors). Guarded text (no names/addresses) is embedded; rebuilds embed only changes; refuses a stale or damaged index (keyword fallback); files written atomically. Handoff: `docs/03-Handoffs/Ralph_2026-11-17-vector-index.md`. |
| `build_index.py` | Builds the vector index from the ingest outputs and logs the spend. Default embeddings use the paid model `text-embedding-3-small` with the team key (only new or changed chunks are sent; the full build on 24 Nov was 3,830 tokens, about US$0.0001). With no key, or `A_EMBED_MODEL=local-tfidf-chargram-v1`, the free local model (`local_embed.py`) is used. If the paid model fails, the old index is kept and a hint is printed. Free-text searches (`ask`, the evals, the search tools) make one short query call (3 s, one try, logged as `embed_query`); if it fails, hybrid search falls back to keyword. The live API only ranks related emails that name V1/V2, and none of the 90 real emails do, so on the real data it makes no query calls. |
| `local_embed.py` | Free, offline embeddings with numpy: TF-IDF over words + character n-grams (typo-tolerant, no synonyms). |
| `ask.py` | Try the search by hand (`python -m backend.unstructured.ask`). |
| `evals.py` | Runs `evals/developer_a_cases.json`. |
| `run_log.py` | Writes the run log page (`docs/04-Testing_Evals/A_run_log.md`) from the local logs: allow-listed fields only, no customer data, leak check before writing. |
| `masking.py` | Shared helper for B/C/D. `mask_text`: emails, NRIC, phones, unit numbers, postal codes, block numbers. `privacy_guard`: all of that plus street addresses and personal names (Title Case, CAPS or lower case); use it on any text sent to an AI endpoint. |

Record shapes, envelopes and telemetry: `docs/02-Design/contracts.md` sections 2–6. Traps: `docs/05-Reviews/trap_list.md`.
Limits and evidence for B/C/D: `docs/03-Handoffs/Ralph_2026-11-16-A-tools-evidence-limits.md`.

## Not done here (on purpose)

- Choosing v1 vs v2 for an email's order number — B's candidate lookup (T-A01). A passes the number and the email date.
- Masking — B/C/D (John, 16 Nov).

## Warnings when sources disagree (issue #46) — for C

The app already has a `conflicts` list in its result (`models.Conflict`) and the UI already draws it
(`ResultView.jsx` → `Conflicts`); `evidence.gather()` just never fills it. A's part is `conflicts.py`:

```python
from backend.unstructured import conflicts

# when the complaint arrives (service.initial): keep only the block claims, safe to store in the session
claims, claim_locators = conflicts.claims_from_email(email_text)

# in evidence.gather(), after the POD card (record = the POD record for this identity)
found = conflicts.find_conflicts(record, claims, claim_locators=claim_locators, identity=identity)
items, cites = conflicts.number_conflicts(found, start_n=start_n + len(bundle['citations']))
bundle['conflicts'].extend(items)
bundle['citations'].extend(cites)
```

On the demo email (`2026-06-19_014`, pick V1-22574) this gives two warnings: **block** (customer 357 and 779;
POD photo 751; order record 751, so trust our records) and **cash on delivery** (order record $12.57; POD slip
shows no cash). On all 80 POD records with no claims it gives 25 cash warnings (the 25 `cod_conflict_with_sql`
flags) and 0 block warnings. The recommendation itself stays with C.
