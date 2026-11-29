# Developer A — run log: how each file was made

*Built 2026-11-24 12:22 SGT by `python -m backend.unstructured.run_log`.*

**No customer data on this page.** It shows only counts, dates, versions, statuses, costs and problem codes.
The files themselves and the raw logs stay in `output/unstructured/`, which git ignores, because the files
hold customer names, phones and addresses.

## 1. How each file was made

| File | Command | Made from | What happens | Model / version | Last made | Result | Cost |
|---|---|---|---|---|---|---|---|
| `emails.jsonl` | `python -m backend.unstructured.ingest` | 90 complaint emails (`data/docs/complaint_emails/*.txt`) | Code reads each email: sender, date, subject, order numbers, complaint type. No AI. | parser `emails-1.0` | 2026-11-22 15:15 SGT | 90 emails: ok 90 | free |
| `policy_chunks.jsonl` | `python -m backend.unstructured.ingest` | The client's case-log Excel, tab "Resolution Guide" | Code turns each rule row and note into one chunk, with its row number for the citation. No AI. | parser `policy-1.1` | 2026-11-22 15:15 SGT | 12 chunks from 1 file: ok 1 | free |
| `manifest.json` | `python -m backend.unstructured.ingest` | The same emails and Excel | One line per input file: fingerprint, parser version, OK or failed, problems found. | — | 2026-11-22 15:15 SGT | 91 lines | free |
| `pod_records.jsonl` | `python -m backend.unstructured.extract_images` | 80 delivery photos (`data/images/proof_of_delivery/`) | AI reads each slip once; the answer is saved. Code then checks every field against the SQL database. | `gpt-4o-mini`, prompt `pod-v1` | first paid read 2026-11-16 15:19 SGT; rebuilt from saved answers 2026-11-17 09:38 SGT | 80 photos: ok 80; key fields match the database 80 of 80 | US$0.3186 for all 81 photos |
| `rate_cards.jsonl` | `python -m backend.unstructured.extract_images` | 1 price list photo (`data/images/rate_cards/`) | AI reads the price table once; the answer is saved. Code checks the prices and surcharges. | `gpt-4o-mini`, prompt `ratecard-v1` | first paid read 2026-11-16 15:19 SGT; rebuilt from saved answers 2026-11-17 09:38 SGT | 1 photo: partial 1 | included above |
| `image_manifest.json` | `python -m backend.unstructured.extract_images` | The same 81 photos | One line per photo: OK, partial or failed, and which file the result went to. | — | 2026-11-17 09:38 SGT | 81 lines | free |
| `index/ (search index)` | `python -m backend.unstructured.build_index` | emails.jsonl + policy_chunks.jsonl | Hides names and addresses, then builds the search index. Default: the online model with the team key (only new or changed pieces are sent). With no key: a free local model. | `text-embedding-3-small` | 2026-11-24 10:52 SGT | rebuilt 9 times | US$0.0001 for all builds (local builds are free) |

Order to run them: `ingest` → `extract_images` (paid; reuses saved answers, so a rerun costs US$0) →
`build_index` → `python -m backend.unstructured.evals` (checks the results).

**The app reads four of these files.** Before it shows a delivery-photo or Resolution Guide answer, it
checks the fingerprint of `pod_records.jsonl`, `image_manifest.json`, `policy_chunks.jsonl`, `manifest.json` (and of the client's Excel).

## 2. Checks on the results

- **Emails:** 90 read. Complaint types: cod_wrong 14, compliment 8, late 11, missing_item 16, thrown_over_gate 8, where_is_parcel 16, wrong_address 17.
- **Emails with an order number:** 82 of 90. Company accounts: 11.
- **Personal data found in emails (counts only):** 34 block numbers, 16 phone numbers.
- **Resolution Guide:** 12 chunks.
- **Delivery photos:** key fields match the database 80 of 80.
- **Price list:** effective from 2026-04-01.

**Warnings the code found** (for a person or the app to look at):

| Code | How many | What it means |
|---|---|---|
| `cod_conflict_with_sql` | 25 photos | cash on the delivery slip is different from the database |
| `remark_contradicts_receiver` | 4 photos | the driver's remark and the receiver box disagree |
| `remark_contradicts_signature` | 7 photos | the driver's remark and the signature box disagree |
| `signature_absent_verify_by_eye` | 1 photo | the AI saw no signature; a person should check the photo. Checked 26 Nov: POD_v1_20659 does carry a signature stroke, so `eye_checks.json` now records it as present (flag cleared after re-running the extraction from cache, 0 calls) |
| `SURCHARGE_SIGN_MISSING` | 1 file | a surcharge row was read without its '+' sign; the code treats it as a surcharge from its label (the price itself is right) |

## 3. AI spend

| Run (SGT) | Tool | Model | Paid calls | Saved answers reused | Tokens in | Tokens out | Cost (US$) |
|---|---|---|---:|---:|---:|---:|---:|
| 2026-11-16 15:19 SGT | `extract_images` | `gpt-4o-mini` | 3 | 0 | 77,109 | 649 | 0.0120 |
| 2026-11-16 15:24 SGT | `extract_images` | `gpt-4o-mini` | 78 | 3 | 2,006,004 | 9,556 | 0.3066 |
| 2026-11-16 15:25 SGT | `extract_images` | `gpt-4o-mini` | 0 | 81 | 0 | 0 | 0.0000 |
| 2026-11-17 09:38 SGT | `extract_images` | `gpt-4o-mini` | 0 | 81 | 0 | 0 | 0.0000 |
| 2026-11-17 14:58 SGT | `build_index` | `local-tfidf-chargram-v1` | 1 | 1 | 0 | 0 | free (local) |
| 2026-11-17 17:06 SGT | `build_index` | `local-tfidf-chargram-v1` | 1 | 1 | 0 | 0 | free (local) |
| 2026-11-17 17:07 SGT | `build_index` | `local-tfidf-chargram-v1` | 1 | 1 | 0 | 0 | free (local) |
| 2026-11-17 19:29 SGT | `build_index` | `local-tfidf-chargram-v1` | 1 | 1 | 0 | 0 | free (local) |
| 2026-11-17 19:44 SGT | `build_index` | `local-tfidf-chargram-v1` | 1 | 1 | 0 | 0 | free (local) |
| 2026-11-17 19:54 SGT | `build_index` | `local-tfidf-chargram-v1` | 1 | 1 | 0 | 0 | free (local) |
| 2026-11-20 10:48 SGT | `build_index` | `local-tfidf-chargram-v1` | 1 | 1 | 0 | 0 | free (local) |
| 2026-11-22 15:15 SGT | `build_index` | `local-tfidf-chargram-v1` | 1 | 1 | 0 | 0 | free (local) |
| 2026-11-23 11:29 SGT | `answer` | `gpt-4o-mini` | 0 | 0 | 25 | 1 | 0.0000 |
| 2026-11-23 14:49 SGT | `guardrail` | `gpt-4o-mini` | 1 | 0 | 75 | 2 | 0.0000 |
| 2026-11-23 14:49 SGT | `answer` | `gpt-4o-mini` | 0 | 0 | 23 | 1 | 0.0000 |
| 2026-11-23 14:49 SGT | `guardrail` | `gpt-4o-mini` | 1 | 0 | 87 | 2 | 0.0000 |
| 2026-11-23 14:49 SGT | `answer` | `gpt-4o-mini` | 0 | 0 | 25 | 1 | 0.0000 |
| 2026-11-23 14:49 SGT | `guardrail` | `gpt-4o-mini` | 1 | 0 | 77 | 2 | 0.0000 |
| 2026-11-23 14:52 SGT | `guardrail` | `gpt-4o-mini` | 1 | 0 | 75 | 2 | 0.0000 |
| 2026-11-23 14:52 SGT | `guardrail` | `gpt-4o-mini` | 1 | 0 | 75 | 2 | 0.0000 |
| 2026-11-24 09:52 SGT | `answer` | `gpt-4o-mini` | 0 | 0 | 23 | 1 | 0.0000 |
| 2026-11-24 09:52 SGT | `answer` | `gpt-4o-mini` | 0 | 0 | 23 | 1 | 0.0000 |
| 2026-11-24 09:53 SGT | `answer` | `gpt-4o-mini` | 0 | 0 | 25 | 1 | 0.0000 |
| 2026-11-24 09:53 SGT | `answer` | `gpt-4o-mini` | 0 | 0 | 25 | 1 | 0.0000 |
| 2026-11-24 09:53 SGT | `answer` | `gpt-4o-mini` | 0 | 0 | 25 | 1 | 0.0000 |
| 2026-11-24 09:53 SGT | `answer` | `gpt-4o-mini` | 0 | 0 | 25 | 1 | 0.0000 |
| 2026-11-24 09:53 SGT | `answer` | `gpt-4o-mini` | 0 | 0 | 23 | 1 | 0.0000 |
| 2026-11-24 10:52 SGT | `build_index` | `text-embedding-3-small` | 1 | 1 | 3,830 | 0 | 0.0001 |
| 2026-11-24 10:53 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 6 | 0 | 0.0000 |
| 2026-11-24 10:53 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 6 | 0 | 0.0000 |
| 2026-11-24 10:53 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 7 | 0 | 0.0000 |
| 2026-11-24 10:53 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 5 | 0 | 0.0000 |
| 2026-11-24 10:53 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 2 | 0 | 0.0000 |
| 2026-11-24 10:53 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 3 | 0 | 0.0000 |
| 2026-11-24 10:53 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 1 | 0 | 0.0000 |
| 2026-11-24 10:53 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 2 | 0 | 0.0000 |
| 2026-11-24 10:53 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 3 | 0 | 0.0000 |
| 2026-11-24 10:53 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 3 | 0 | 0.0000 |
| 2026-11-24 10:53 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 2 | 0 | 0.0000 |
| 2026-11-24 10:53 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 3 | 0 | 0.0000 |
| 2026-11-24 10:53 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 4 | 0 | 0.0000 |
| 2026-11-24 10:53 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 10 | 0 | 0.0000 |
| 2026-11-24 10:54 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 2 | 0 | 0.0000 |
| 2026-11-24 10:54 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 3 | 0 | 0.0000 |
| 2026-11-24 10:54 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 1 | 0 | 0.0000 |
| 2026-11-24 10:54 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 2 | 0 | 0.0000 |
| 2026-11-24 10:54 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 3 | 0 | 0.0000 |
| 2026-11-24 10:54 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 4 | 0 | 0.0000 |
| 2026-11-24 10:54 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 2 | 0 | 0.0000 |
| 2026-11-24 10:58 SGT | `answer` | `gpt-4o-mini` | 0 | 0 | 23 | 1 | 0.0000 |
| 2026-11-24 10:58 SGT | `answer` | `gpt-4o-mini` | 0 | 0 | 23 | 1 | 0.0000 |
| 2026-11-24 10:58 SGT | `answer` | `gpt-4o-mini` | 0 | 0 | 25 | 1 | 0.0000 |
| 2026-11-24 10:58 SGT | `answer` | `gpt-4o-mini` | 0 | 0 | 25 | 1 | 0.0000 |
| 2026-11-24 10:58 SGT | `answer` | `gpt-4o-mini` | 0 | 0 | 23 | 1 | 0.0000 |
| 2026-11-24 10:58 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 9 | 0 | 0.0000 |
| 2026-11-24 10:58 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 4 | 0 | 0.0000 |
| 2026-11-24 11:07 SGT | `answer` | `gpt-4o-mini` | 0 | 0 | 25 | 1 | 0.0000 |
| 2026-11-24 11:07 SGT | `answer` | `gpt-4o-mini` | 0 | 0 | 25 | 1 | 0.0000 |
| 2026-11-24 11:07 SGT | `answer` | `gpt-4o-mini` | 0 | 0 | 25 | 1 | 0.0000 |
| 2026-11-24 11:07 SGT | `answer` | `gpt-4o-mini` | 0 | 0 | 23 | 1 | 0.0000 |
| 2026-11-24 11:07 SGT | `answer` | `gpt-4o-mini` | 0 | 0 | 23 | 1 | 0.0000 |
| 2026-11-24 11:07 SGT | `answer` | `gpt-4o-mini` | 0 | 0 | 23 | 1 | 0.0000 |
| 2026-11-24 11:07 SGT | `answer` | `gpt-4o-mini` | 0 | 0 | 25 | 1 | 0.0000 |
| 2026-11-24 11:07 SGT | `answer` | `gpt-4o-mini` | 0 | 0 | 25 | 1 | 0.0000 |
| 2026-11-24 11:07 SGT | `answer` | `gpt-4o-mini` | 0 | 0 | 25 | 1 | 0.0000 |
| 2026-11-24 12:21 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 6 | 0 | 0.0000 |
| 2026-11-24 12:21 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 6 | 0 | 0.0000 |
| 2026-11-24 12:21 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 7 | 0 | 0.0000 |
| 2026-11-24 12:21 SGT | `embed_query` | `text-embedding-3-small` | 1 | 0 | 5 | 0 | 0.0000 |

**Total: US$0.3188 of the US$50 team budget (0.64%).** Shared record: `docs/04-Testing_Evals/api_spend.md`.
`build_index` with the local model shows one "paid call" per run but costs nothing; `embed_query` rows are search queries sent to the paid model (from `ask`, the evals or the search tools), a few tokens each.
This table reads only this laptop's own spend log. Build this page on the laptop that made the paid photo reads (Developer A's), or the total will show too low.

## 4. Tool activity (every search, lookup and photo read)

1115 log lines, 2026-11-16 14:37 SGT to 2026-11-24 12:21 SGT.

| Tool | Calls | Result | Why it failed | Typical time (ms) | Tokens | Cost (US$) |
|---|---:|---|---|---:|---:|---:|
| `embed_index` | 4 | failed 2, ok 2 | `HTTP_429` 2 | 4496 | 3,830 | 0.0001 |
| `embed_query` | 27 | ok 27 | — | 256 | 111 | 0.0000 |
| `guardrail` | 5 | ok 5 | — | 695 | 399 | 0.0001 |
| `pod_extract` | 242 | ok 242 | — | 0 | 2,067,233 | 0.3145 |
| `ratecard_extract` | 4 | ok 4 | — | 0 | 26,085 | 0.0041 |
| `search_emails` | 242 | found 101, not_found 141 | — | 1 | 0 | 0.0000 |
| `search_policy` | 591 | failed 3, found 477, not_found 111 | `SOURCE_MISSING` 3 | 0 | 0 | 0.0000 |

Photo reads (`pod_extract`, `ratecard_extract`) include reruns that reused saved answers, which take 0 ms and cost nothing.
- `HTTP_429`: the team AI key had no credit left, so the paid model refused; search uses the free local model.
- `SOURCE_MISSING`: the input file was not there yet when the tool ran.

## 5. Where the raw logs are (local only, never on GitHub)

| Log | What it records |
|---|---|
| `output/unstructured/manifest.json` | Each email and the Excel: fingerprint, parser, status |
| `output/unstructured/image_manifest.json` | Each photo: status, warnings, where the result went |
| `output/unstructured/spend_log.jsonl` | Each AI run: calls, tokens, cost |
| `output/unstructured/telemetry.jsonl` | Each tool call: tool, status, time, tokens (no text) |

To refresh this page after a new run: `python -m backend.unstructured.run_log`.
