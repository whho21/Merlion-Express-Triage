# Architecture proposal — ingestion, embeddings and RAG

- **Reviewed:** 22 Nov 2026 (SGT).
- **Status:** checkpoint design with staged integration.

## 1. Tech stack and executive summary

The first release combines MySQL operational/case data with cited JSONL evidence and a local vector index. A Python HTTP API serves complaint triage and SQL-based weekly reporting to React screens; order RAG combines exact tools, keyword/category search and vector re-ranking (local TF-IDF char-gram embeddings; a language-model embedder remains optional) before applying code-based rules and generating a cited answer or abstention.

Preparation runs offline. Requests query the published data without repeating ingestion or image extraction. The SQLite session store preserves completed turns across restarts. The assistant recommends actions only.

| Layer | Technology / role | Release status |
|---|---|---|
| Frontend | React 19, JavaScript, Vite 8; HTTP/JSON client | Screens implemented with demo/live profiles and verified on live data by D (21–22 Nov). |
| API and services | FastAPI with explicit Python service functions for complaint triage, sessions and weekly reporting | All six HTTP routes live with MySQL candidate lookup, full assessment, published weekly aggregates and opt-in answer phrasing; POST deduplication remains open. |
| Structured data | MySQL 8 via Docker Compose; SQL facts, canonical complaints and reporting views | Source import documented; case tables, loaders and both weekly views implemented and verified (505 raw → 500 canonical). |
| Evidence preparation | Python standard-library parsers, native XLSX reader, cached vision extraction; JSONL + source manifests | Text/image ingestion and file-backed tools implemented. |
| Retrieval | Exact category and order tools, keyword search and masked hybrid retrieval | A's FAISS index, SQLite chunk store and multi-source complaint retrieval are live. |
| Models | Class-provided endpoint for vision and opt-in answer phrasing, with local embeddings for retrieval | Cached vision calls, offline embeddings and opt-in answer phrasing are live; spend is logged locally. |
| Sessions and telemetry | SQLite sessions and correlated request/tool logs | Saved state survives restart and is verified on live data; cross-owner spend consolidation remains open. |

Detailed release design: [editable SVG](./merlion-express-technical-architecture_v1.1.drawio.svg) · [draw.io source](./merlion-express-technical-architecture_v1.1.drawio).

### Complaint workflow decision

For the 20 November checkpoint and the first end-to-end integration, orchestrate triage with explicit Python service functions behind the FastAPI routes. Use the existing SQLite session store for candidate clarification, follow-ups and recovery of completed turns. Keep order identity, source selection, calculations, policy assessment and citation checks deterministic. The model can draft a response from verified evidence once the assessment stage is ready.

The target sequence is **validate → resolve order → clarify if needed → retrieve evidence → assess policy → validate citations → respond**. The implemented code covers the full sequence through assessment, with deterministic follow-up answers and opt-in model phrasing.



## 2. Standalone modules

Each preparation module runs independently of HTTP requests. Paths marked **proposed** describe new modules, not existing commands; implemented behaviour is named with its current location.

| Module | Input → output | Status |
|---|---|---|
| `backend.structured.bootstrap` | Initial SQL dump → `merlion_express`; apply versioned application DDL/views | Implemented as the manual import plus `database/case_log_migration.sql`. |
| `backend.structured.case_ingest` | Workbook **Case Log** → lossless `raw_case_log` | Implemented as `database/load_case_log.py` with the workbook-hash duplicate replay guard. |
| `backend.structured.case_transform` | Raw cases + operational facts → canonical cases, member lineage and weekly views | Implemented as `database/load_clean_cases.py` with zone/driver enrichment under `client-dedup-v1`. |
| `backend.structured.gps_ingest` | GPS JSONL → validated driver/time index, initially file-backed | Request-time file-backed lookup is implemented (`backend/api_service/gps.py`); SQL ingestion stays proposed, retaining epoch/source lines and the client-authorised +8 h alignment (Q09). |
| `backend.structured.reference_seed` | Reviewed town/zone mappings and sourced SG calendar → versioned lookup files | Implemented as `database/populate_clean_zones.py` with the reviewed town mapping and the SG holiday calendar in `backend/api_service/public_holidays.py`. |
| `backend.unstructured.ingest` | Emails + workbook **Resolution Guide** → `emails.jsonl`, `policy_chunks.jsonl`, manifest | Implemented: `emails.py`, `policy.py`, `xlsx.py`. |
| `backend.unstructured.extract_images` | POD/rate images → `pod_records.jsonl`, `rate_cards.jsonl`, image manifest | Implemented: vision extraction, cache and SQL-dump validation. |
| `backend.unstructured.build_index` | Masked email/guide chunks → local embeddings, FAISS index and SQLite chunk metadata | Implemented by A. |
| `backend.rag.retrieve` | Query → exact/keyword/vector hits plus SQL, GPS, POD and rate evidence | Implemented in the complaint service (`backend/api_service/evidence.py`) over the file-backed tools. |
| `backend.rag.answer` | Evidence + deterministic policy/rate checks → checked answer, citations and saved session | Implemented with deterministic answers and opt-in model phrasing (`backend/api_service/answer.py`). |
| `backend.api_service.app` | Validated HTTP requests → triage/session responses or weekly summaries | Implemented. The MySQL order provider and weekly data source are configured separately. |


## 3. Database: current and final design

Keep one MySQL database, `merlion_express`. The source dump creates/seeds the three instructor tables; the immediate-delivery case tables and views are implemented and verified, and the future tables below remain design targets.

| State | Tables / storage |
|---|---|
| Available source schema | `drivers`, `orders`, `deliveries`; expected seed counts: 40 / 25,833 / 24,802. Preserve them unchanged. |
| Immediate delivery — implemented | Add `raw_case_log`, `clean_cases`, `clean_case_members`; create `view_weekly_complaints_by_driver` and `view_weekly_complaints_by_zone`. |
| Future operational tables | `clean_drivers`, `clean_orders`, `clean_deliveries_latest`, `clean_gps_pings`, `clean_zone_mapping`, `clean_calendar_dates`. |
| Future evidence tables | `clean_complaint_emails`, `clean_pod_evidence`, `clean_policy_rules`, `clean_rate_cards`, `clean_rate_prices`, `clean_rate_surcharges`. |
| Future metadata tables | `meta_source_documents`, `meta_ingestion_runs`; import existing file-manifest lineage. |
| Retrieval and session stores | A's versioned FAISS index and SQLite chunk/citation metadata. C's separate SQLite session store preserves complaint state across restarts. |

Order identity is `(system_version, order_id)`; raw `orders` has no declared primary key. The case relationship is `raw_case_log` → `clean_case_members` → `clean_cases`: preserve all 505 source rows, then map them to reviewed canonical complaints.

The fuller SQL design has **3 instructor + 17 application tables**; 14 application tables remain future enhancements. The demo keeps POD, rate, email and policy evidence in JSONL. See the [database inventory](database-design_2026-11-16.md#3-complete-proposed-data-table-inventory) for the optional expansion.

## 4. Compact release flow

This diagram shows the target integrated flow. The HTTP service, order lookup, session store, file-backed retrieval, assessment and published weekly aggregates are implemented; answer phrasing is opt-in.

### Mermaid diagram

```mermaid
%%{init: {"flowchart": {"padding": 20, "nodeSpacing": 40, "rankSpacing": 55, "subGraphTitleMargin": {"top": 12, "bottom": 24}}}}%%
flowchart LR
  subgraph PREP["Offline preparation"]
    S["SQL / cases / GPS ingestion"] -.-> D[("MySQL facts + cases<br/>Weekly views")]
    S -.-> G[("GPS + lookup files")]
    U["Text + image ingestion"] -.-> J[("Four cited JSONL stores")]
    J -. "email / guide only" .-> V["Chunk + mask + embed<br/>FAISS + citations"]
    D --> X["Published data access<br/>SQL / files / vector index"]
    G --> X
    J --> F["Published JSONL files"]
    F --> X
    V --> X
  end
  subgraph BE["Request-time<br/>Python backend"]
    API["FastAPI + input guards"] --> Q["Python complaint workflow<br/>Resolve → evidence → assess → answer"]
    API --> W["Weekly SQL reporting"]
    API <--> P[("SQLite sessions")]
    Q --> O["Citation + PII checks<br/>Answer / clarify / abstain"]
    W --> O
  end
  subgraph FE["React frontend"]
    UI["Triage / weekly screens"]
    H["How it works · static"]
  end
  UI --> API
  X --> Q
  X -- "SQL views" --> W
```

Solid arrows show request-time dependencies; dashed arrows show offline preparation. The API returns validated JSON to the calling screen; the static explainer makes no API calls.

**Indexing:** reuse guide rows and source-bounded email chunks; retain original locators alongside masked text. Cache vectors by source/chunk hash, masking/chunker version and embedding model/dimension; publish the index with its matching SQL/file batch.

**Query:** resolve order candidates with parameterised SQL; ask for clarification if ambiguous. Embed the masked question with the same model, combine top-k semantic hits with existing keyword/category tools, and filter by the resolved order/source version where applicable.

**Answer:** combine cited text with exact SQL/POD/GPS/rate results; calculate charges and enforce guide limits in code. Send only the necessary masked context to the answer model, validate claim support and citations, then persist and return the result; missing/conflicting evidence stays explicit.

Embeddings retrieve relevant text; SQL and code establish identities, joins and calculations. Evaluate hybrid retrieval against the lexical baseline before enabling it by default.

### Design

![System Design](../assets/merlion-express-technical-architecture_v1.1.drawio.png)

## 5. Frontend screens and API calls

These paths match [`frontend/src/api/client.js`](../../frontend/src/api/client.js). D and C agreed the HTTP-01–03/06 contract; the weekly routes publish B's reviewed aggregates live.

| Screen | Calls | Displays |
|---|---|---|
| Complaint triage — `#/triage` | `POST /api/complaints` (`email_text`, optional `session_id`); `POST /api/sessions/{id}/messages` (`message` / `selected_candidate`); `GET /api/sessions/{id}` | Complaint form, candidate clarification, evidence/conflicts, recommendation or abstention, citations, follow-up and recovery. |
| Weekly analysis — `#/weekly` | `GET /api/weekly/weeks`; `GET /api/weekly?week_start=YYYY-MM-DD` | Counts, drivers/zones, trends, guide gaps, duplicates and unknown attribution; sourced from canonical-case SQL, not vector search. |
| How it works — `#/how-it-works` | None; static content | Flow, guardrails and limitations; align wording with verified backend behaviour. |

`/api/health` is declared in the client route map but currently has no screen caller. The browser stores the last session ID; server persistence must store the actual state. Real API mode uses `VITE_USE_MOCK=false`; an empty `VITE_API_BASE_URL` means same-origin `/api` calls.

## 6. Client rules and release checks

Apply [client clarifications Q01–Q43](../00-Biz_Requirements/client_qa_v04_draft1.xlsx): one complaint per case; guide v2 for every date; address-derived operations zones distinct from pricing zones; honest missing-POD/latest-attempt limits; the client-authorised GPS +8 h alignment (Q09 — the team's finding, not vendor-confirmed). Apply the April card retrospectively, inclusive weight limits and standard service, deriving CBD/holiday inputs and referring unconfirmed attempt charges.

Verify fresh setup/reruns, canonical-case counts, citations, retrieval relevance, source/index consistency, API contracts and session recovery. Acceptance requires at least 20 evals including two refusals, five kill-shot phrasings, dependency-failure handling and request/tool spend traces. The regex masking helper needs additional personal-name coverage before embedding/answer exposure; these checks remain release work, not claimed passes.
