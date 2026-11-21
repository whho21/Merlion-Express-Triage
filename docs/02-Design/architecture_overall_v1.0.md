# Architecture proposal — ingestion, embeddings and RAG

- **Reviewed:** 18 Nov 2026 (SGT).
- **Status:** checkpoint design with staged integration.

## 1. Tech stack and executive summary

The first release combines MySQL operational/case data with cited JSONL evidence and a local semantic index. A Python HTTP API serves complaint triage and SQL-based weekly reporting to React screens; order RAG combines exact tools, keyword/category search and semantic retrieval before applying code-based rules and generating a cited answer or abstention.

Preparation runs offline. Requests query the published data without repeating ingestion or image extraction. The SQLite session store preserves completed turns across restarts. The assistant recommends actions only.

| Layer | Technology / role | Release status |
|---|---|---|
| Frontend | React 19, JavaScript, Vite 8; HTTP/JSON client | Screens implemented in mock mode; live API integration pending. |
| API and services | FastAPI with explicit Python service functions for complaint triage, sessions and weekly reporting | HTTP routes, MySQL candidate lookup and cached POD/policy adapters implemented. Complete resolution assessment, answer generation and published weekly aggregates remain pending. |
| Structured data | MySQL 8 via Docker Compose; SQL facts, canonical complaints and reporting views | Source import documented; application DDL/loaders pending. |
| Evidence preparation | Python standard-library parsers, native XLSX reader, cached vision extraction; JSONL + source manifests | Text/image ingestion and file-backed tools implemented. |
| Retrieval | Exact category and order tools, keyword search and masked hybrid retrieval | A's FAISS index and SQLite chunk store are implemented. Multi-source retrieval in the complaint service remains pending. |
| Models | Class-provided endpoint for vision and planned answer generation, with local embeddings for retrieval | Cached vision calls and offline embeddings are available. Answer generation remains pending. |
| Sessions and telemetry | SQLite sessions and correlated request/tool logs | Saved state survives restart. Full model usage and spend consolidation remain pending. |

Detailed release design: [editable SVG](./merlion-express-technical-architecture_v1.1.drawio.svg) · [draw.io source](./merlion-express-technical-architecture_v1.1.drawio).

### Complaint workflow decision

For the 20 November checkpoint and the first end-to-end integration, orchestrate triage with explicit Python service functions behind the FastAPI routes. Use the existing SQLite session store for candidate clarification, follow-ups and recovery of completed turns. Keep order identity, source selection, calculations, policy assessment and citation checks deterministic. The model can draft a response from verified evidence once the assessment stage is ready.

The target sequence is **validate → resolve order → clarify if needed → retrieve evidence → assess policy → validate citations → respond**. The current code covers order resolution, clarification, cached POD/policy evidence and session recovery. Assessment and answer generation are pending.

C will revisit LangGraph after the checkpoint and once D and E have verified the live React → API → cited SQL/image flow. Consider a small prototype if the workflow needs to resume an interrupted turn, pause for human review mid-run, or manage several interdependent evidence branches. Run it behind the existing HTTP contracts and determine how graph checkpoints would relate to the existing SQLite session records before adopting it. Compare candidate selection, abstention, citation integrity and restart recovery against the Python baseline. LangGraph adoption is optional.

## 2. Standalone modules

Each preparation module runs independently of HTTP requests. Paths marked **proposed** describe new modules, not existing commands.

| Module | Input → output | Status |
|---|---|---|
| `backend.structured.bootstrap` | Initial SQL dump → `merlion_express`; apply versioned application DDL/views | Proposed; manual import exists. |
| `backend.structured.case_ingest` | Workbook **Case Log** → lossless `raw_case_log` | Proposed. |
| `backend.structured.case_transform` | Raw cases + operational facts → canonical cases, member lineage and weekly views | Proposed; preserve duplicates before reviewed deduplication. |
| `backend.structured.gps_ingest` | GPS JSONL → validated driver/time index, initially file-backed | Proposed; retain epoch/source lines and verify clock alignment. |
| `backend.structured.reference_seed` | Reviewed town/zone mappings and sourced SG calendar → versioned lookup files | Proposed; distinguish operations zones from price zones. |
| `backend.unstructured.ingest` | Emails + workbook **Resolution Guide** → `emails.jsonl`, `policy_chunks.jsonl`, manifest | Implemented: `emails.py`, `policy.py`, `xlsx.py`. |
| `backend.unstructured.extract_images` | POD/rate images → `pod_records.jsonl`, `rate_cards.jsonl`, image manifest | Implemented: vision extraction, cache and SQL-dump validation. |
| `backend.unstructured.build_index` | Masked email/guide chunks → local embeddings, FAISS index and SQLite chunk metadata | Implemented by A. |
| `backend.rag.retrieve` | Query → exact/keyword/vector hits plus SQL, GPS, POD and rate evidence | Proposed integration; existing file-backed tools available. |
| `backend.rag.answer` | Evidence + deterministic policy/rate checks → checked answer, citations and saved session | Proposed. |
| `backend.api_service.app` | Validated HTTP requests → triage/session responses or weekly summaries | Implemented. The MySQL order provider and weekly data source are configured separately. |

**Setup order:** bootstrap → reference seeds → case ingest/transform + GPS preparation + text/image ingestion → embedding index → validate/publish one batch. Preserve hashes and rule/model versions; identical inputs reuse outputs, and later SQL dumps enter staging instead of overwriting application tables.

## 3. Database: current and final design

Keep one MySQL database, `merlion_express`. The source dump creates/seeds the three instructor tables; the remaining objects below are design targets, not verified live tables.

| State | Tables / storage |
|---|---|
| Available source schema | `drivers`, `orders`, `deliveries`; expected seed counts: 40 / 25,833 / 24,802. Preserve them unchanged. |
| Immediate delivery — pending | Add `raw_case_log`, `clean_cases`, `clean_case_members`; create `view_weekly_complaints_by_driver` and `view_weekly_complaints_by_zone`. |
| Future operational tables | `clean_drivers`, `clean_orders`, `clean_deliveries_latest`, `clean_gps_pings`, `clean_zone_mapping`, `clean_calendar_dates`. |
| Future evidence tables | `clean_complaint_emails`, `clean_pod_evidence`, `clean_policy_rules`, `clean_rate_cards`, `clean_rate_prices`, `clean_rate_surcharges`. |
| Future metadata tables | `meta_source_documents`, `meta_ingestion_runs`; import existing file-manifest lineage. |
| Retrieval and session stores | A's versioned FAISS index and SQLite chunk/citation metadata. C's separate SQLite session store preserves complaint state across restarts. |

Order identity is `(system_version, order_id)`; raw `orders` has no declared primary key. The case relationship is `raw_case_log` → `clean_case_members` → `clean_cases`: preserve all 505 source rows, then map them to reviewed canonical complaints.

The fuller SQL design has **3 instructor + 17 application tables**; 14 application tables remain future enhancements. The demo keeps POD, rate, email and policy evidence in JSONL. See the [database inventory](database-design_2026-11-16.md#3-complete-proposed-data-table-inventory) for the optional expansion.

## 4. Compact release flow

This diagram shows the target integrated flow. The HTTP service, order lookup, session store and file-backed retrieval are implemented. Published weekly aggregates and complete complaint assessment and answer generation remain pending.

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

## 5. Frontend screens and API calls

These paths match [`frontend/src/api/client.js`](../../frontend/src/api/client.js). D and C agreed the HTTP-01–03/06 contract. The weekly routes exist behind an injectable source and await published aggregates.

| Screen | Calls | Displays |
|---|---|---|
| Complaint triage — `#/triage` | `POST /api/complaints` (`email_text`, optional `session_id`); `POST /api/sessions/{id}/messages` (`message` / `selected_candidate`); `GET /api/sessions/{id}` | Complaint form, candidate clarification, evidence/conflicts, recommendation or abstention, citations, follow-up and recovery. |
| Weekly analysis — `#/weekly` | `GET /api/weekly/weeks`; `GET /api/weekly?week_start=YYYY-MM-DD` | Counts, drivers/zones, trends, guide gaps, duplicates and unknown attribution; sourced from canonical-case SQL, not vector search. |
| How it works — `#/how-it-works` | None; static content | Flow, guardrails and limitations; align wording with verified backend behaviour. |

`/api/health` is declared in the client route map but currently has no screen caller. The browser stores the last session ID; server persistence must store the actual state. Real API mode requires `VITE_USE_MOCK=false` and a nonempty `VITE_API_BASE_URL`.

## 6. Client rules and release checks

Apply [client clarifications Q01–Q08](../00-Biz_Requirements/client_qa_v02.xlsx): one complaint per case; guide v2 for every date; address-derived operations zones distinct from pricing zones; honest missing-POD/latest-attempt limits; validated GPS alignment. Apply the April card retrospectively, inclusive weight limits and standard service, deriving CBD/holiday inputs and referring unconfirmed attempt charges.

Verify fresh setup/reruns, canonical-case counts, citations, retrieval relevance, source/index consistency, API contracts and session recovery. Acceptance requires at least 20 evals including two refusals, five kill-shot phrasings, dependency-failure handling and request/tool spend traces. The regex masking helper needs additional personal-name coverage before embedding/answer exposure; these checks remain release work, not claimed passes.
