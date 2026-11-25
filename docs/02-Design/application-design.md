# Merlion Express application design

**Version 1.1 · 25 November 2026 · John Phang**

This document describes the implemented application in this checkout.

- The customer service assistant processes one complaint email, identifies a relevant order, gathers evidence and returns a cited recommendation, referral or explanation of insufficient evidence. 

- A separate Weekly Insights screen reads historical case data. 

- The assistant prepares decisions for a human customer service agent. 

The code paths named below are the evidence for each design claim.

## 1. System overview

| Layer | Runtime and data | Responsibility | Implementation |
| --- | --- | --- | --- |
| Structured | Python, MySQL 8, operational records and case history | Identify V1/V2 orders, read the latest delivery, driver and account history | [SQL provider](../../backend/api_service/sql_provider.py), [case loaders](../../database/load_clean_cases.py) |
| Unstructured | Python, text parsers, optional vision model, JSONL, SQLite and FAISS | Prepare email, guide, POD and rate-card evidence with source locators | [Unstructured package](../../backend/unstructured/README.md) |
| Frontend | React 19 and Vite | Complaint workspace, evidence and citations, follow-ups, recent cases and Weekly Insights | [Frontend source](../../frontend/src/App.jsx), [configuration](../../frontend/src/config.js) |
| Database | MySQL plus separate SQLite stores | Persist operational/case facts, search metadata and complaint sessions | [Migration](../../database/case_log_migration.sql), [session store](../../backend/api_service/store.py), [vector index](../../backend/unstructured/vector_index.py) |
| API service | FastAPI | Apply guards, verify order identity, gather and assess evidence, maintain sessions, serve weekly aggregates | [App](../../backend/api_service/app.py), [evidence adapter](../../backend/api_service/evidence.py) |

The live application composes these layers through `create_live_app()`. Offline ingestion and index construction are separate commands. API requests consume the published outputs. [Live factory](../../backend/api_service/app.py) · [Ingestion](../../backend/unstructured/ingest.py) · [Index builder](../../backend/unstructured/build_index.py)

## 2. Structured data techniques

| Technique | How it works | Use in the application | Code |
| --- | --- | --- | --- |
| Composite order identity | Pair `system_version` with `order_id`. Match candidate creation dates against the email's Singapore date. | V1 and V2 reuse numbers. A date can exclude a future order. Remaining ambiguity goes to the agent. | [Provider](../../backend/api_service/sql_provider.py), [validation](../../backend/api_service/service.py) |
| Parameterised SQL and bounded candidates | Query the seeded `orders` table with parameters and reject an excessive candidate set. | Limits accidental cross-order matches and unbounded results. | [Provider](../../backend/api_service/sql_provider.py) |
| Snapshot revalidation | Re-read the selected order and source fingerprint before using a browser selection. | A stale or changed candidate cannot silently become a different customer's order. | [Provider](../../backend/api_service/sql_provider.py), [session route](../../backend/api_service/app.py) |
| Cross-record corroboration | Compare the complaint record's customer against the chosen order internally. | A mismatch asks the agent to confirm the order without publishing comparison names. | [Service](../../backend/api_service/service.py) |
| Latest delivery and driver lookup | Read the order's recorded delivery outcome and associated driver. | Delivery state and timing inform trace, refund and re-delivery rules. Earlier attempt lines are unavailable in the export. | [Provider](../../backend/api_service/sql_provider.py) |
| Corporate complaint threshold | Count logged complaints for the corporate account and calendar month, then include the incoming complaint in the threshold check. | Three or more requires Head of CX approval. A customer's unverified claim is not a substitute for logged history. | [Corporate rules](../../backend/api_service/corporate.py), [API](../../backend/api_service/app.py) |
| GPS alignment and time-window matching | Match driver pings near the recorded delivery under the documented eight-hour alignment. | Present a chart and closest ping with the timezone assumption and location limits. | [GPS](../../backend/api_service/gps.py), [API](../../backend/api_service/app.py) |

## 3. Unstructured data and GenAI techniques

| Technique | Preparation or query path | Application behaviour | Code |
| --- | --- | --- | --- |
| Multimodal ingestion | Parse `.txt` complaint emails and the Resolution Guide workbook. Extract structured fields from POD and rate-card images with an optional vision model. | Text becomes cited JSONL records. Image observations are normalised, confidence-marked and checked against SQL where possible. | [Ingest](../../backend/unstructured/ingest.py), [image extraction](../../backend/unstructured/extract_images.py), [POD](../../backend/unstructured/pod.py), [rate card](../../backend/unstructured/ratecard.py) |
| Image-result cache | Key extraction by image SHA-256, prompt version and model. | Repeated ingestion can reuse a prior extraction and record the cache hit and spend. | [Cache](../../backend/unstructured/cache.py), [extractor](../../backend/unstructured/extract_images.py) |
| Natural-unit chunking | Index one email per chunk and one guide row or note per chunk. Keep source references and row or character locators. | A retrieved hit can be traced back to the original source. | [Vector index](../../backend/unstructured/vector_index.py), [guide parser](../../backend/unstructured/policy.py) |
| Lexical search | Token ranking with ordinary-word synonyms and exact order/category filtering. | Searches remain available without a vector index or model endpoint. | [Search](../../backend/unstructured/search.py) |
| Vector retrieval | Mask indexed text and query text, then use either a hosted embedding model or locally fitted word and character n-gram TF-IDF vectors with FAISS. | Semantic or character-tolerant matches supplement lexical ranking. The local model requires no embedding API calls. | [Index](../../backend/unstructured/vector_index.py), [local embedder](../../backend/unstructured/local_embed.py), [privacy guard](../../backend/unstructured/masking.py) |
| Reciprocal-rank fusion | Combine keyword and vector rankings with RRF when `mode="hybrid"`. | A missing, stale or unavailable vector index falls back to keyword ranking with a labelled retrieval method. | [Search](../../backend/unstructured/search.py) |
| Verified-email re-ranking | First require an explicitly system-qualified email matching the chosen `(V1/V2, order_id)`. Optionally sort that verified set using a vector query formed from an allowed complaint category. | Semantic similarity affects order within eligible emails. It cannot make another order's email eligible. | [Evidence adapter](../../backend/api_service/evidence.py) |
| Source integrity checks | Verify source paths, hashes, image identities, guide rows and email character offsets against manifests and original files. Reject mid-request source changes. | Cited facts stay tied to the published batch and original source. | [Evidence adapter](../../backend/api_service/evidence.py) |
| Cross-source conflict checks | Compare supported customer claims, POD observations and order facts, preserving citations on disagreements. | Conflicting facts become explicit warnings and can prevent an unsupported decision. | [Conflict module](../../backend/unstructured/conflicts.py), [assessment](../../backend/api_service/app.py) |

The JSONL outputs and image manifests live in `output/unstructured/`. That directory can contain unmasked source content and also holds the spend log. The index stores text and citation metadata in its own SQLite file and vectors in FAISS. The live session SQLite file is a separate store. [Unstructured README](../../backend/unstructured/README.md) · [Index](../../backend/unstructured/vector_index.py) · [Sessions](../../backend/api_service/store.py)

## 4. Frontend engineering

| Technique | User-visible effect | Code |
| --- | --- | --- |
| React Context with reducer | Keeps the active complaint, candidate selection, follow-ups and restored case in one workspace. | [Context](../../frontend/src/contexts/TriageContext.jsx), [reducer](../../frontend/src/reducers/triageReducer.js) |
| Feature-specific demo/live configuration | Each of triage and weekly can use the real API or an explicitly labelled fixture. A live request failure shows an error. | [Configuration](../../frontend/src/config.js), [client](../../frontend/src/api/client.js) |
| Browser-side date validation | When a pasted email has no `Date:` header, ask the agent for an email date before submission. | [Complaint form](../../frontend/src/components/triage/ComplaintForm.jsx), [date utilities](../../frontend/src/utils/emailDate.js) |
| Candidate and evidence UI | Shows masked V1/V2 options, order and evidence cards, limitations, citations and a suggested reply. | [Result view](../../frontend/src/components/triage/ResultView.jsx), [citations](../../frontend/src/components/triage/Citations.jsx) |
| Recent-case pointer | Keep recent session IDs in browser storage and load the actual saved result from the API. | [Recent cases](../../frontend/src/components/triage/RecentCases.jsx), [session utility](../../frontend/src/utils/session.js) |
| Weekly visualisation | Filter by zone, preserve Unknown attribution, show trends, distributions, source definitions and model spend. | [Weekly page](../../frontend/src/pages/WeeklyPage.jsx), [charts](../../frontend/src/components/charts/ChartFrame.jsx) |

The suggested reply is editable and **Reply** copies it for the agent. It is built in the frontend from the saved result. [Result view](../../frontend/src/components/triage/ResultView.jsx)

## 5. Database and persistence engineering

| Store | Data and design | Operational consequence | Code |
| --- | --- | --- | --- |
| MySQL source tables | `orders`, `deliveries` and `drivers` from the seeded operational package. | Read-only operational facts drive triage. | [SQL provider](../../backend/api_service/sql_provider.py), [seed instructions](../../database/createdb_seed_sql_data.md) |
| MySQL case tables | `raw_case_log` keeps source rows and workbook hashes. `clean_case_members` maps each raw row to a canonical `clean_cases` row. | Repeated workbook rows are traceable, and replaying the same source row is guarded by a unique key. | [Migration](../../database/case_log_migration.sql), [raw loader](../../database/load_case_log.py), [clean loader](../../database/load_clean_cases.py) |
| MySQL reporting views | Weekly complaint counts by driver and zone exclude compliments and retain Unknown attribution. | The dashboard reads canonical cases rather than counting the incoming triage session as a new historical case. | [Migration](../../database/case_log_migration.sql), [weekly source](../../backend/api_service/weekly.py) |
| SQLite retrieval store and FAISS | Chunk text, locators, metadata and embedding cache sit in `a_index.sqlite`; vectors sit in `a_index.faiss`. Source and index checksums detect stale or damaged publication. | Changed text requires a rebuilt index; the keyword path remains available during index failures. | [Vector index](../../backend/unstructured/vector_index.py) |
| SQLite session store | Sanitised workflow state persists in `output/api/sessions.sqlite3`. A conditional update compares the bytes last read. | Recovery retains decisions and follow-ups after a restart. Concurrent updates return a conflict instead of overwriting a turn. | [Session store](../../backend/api_service/store.py), [API](../../backend/api_service/app.py) |

## 6. API service and deterministic decision boundary

The live FastAPI factory checks triage and weekly dependencies independently. HTTP routes submit complaints, continue or restore sessions, serve cited images, return the weekly report and publish feature readiness. Errors use safe messages and retry indicators. [App](../../backend/api_service/app.py) · [weekly source](../../backend/api_service/weekly.py)

### 6.1 What is deterministic, and why

Here **deterministic** means the same verified input, source snapshot and rules produce the same decision. Changes to source data or rule versions can change the result. This matters because refund eligibility, recipient identity and approval requirements need an explanation the agent can verify. [Assessment](../../backend/api_service/app.py) · [validation](../../backend/api_service/service.py)

| Decision or operation | Deterministic inputs and rule | Why the boundary matters | Code |
| --- | --- | --- | --- |
| Policy-override refusal | Recognised override/verification language is rejected before order lookup. | An email cannot grant itself authority over the rules. | [Service](../../backend/api_service/service.py) |
| Order eligibility | Parse date and order references, exclude orders created after the email, require a human choice for remaining V1/V2 collisions. | A shared number does not establish customer identity. | [Service](../../backend/api_service/service.py), [SQL provider](../../backend/api_service/sql_provider.py) |
| Evidence selection | Exact guide category and composite order identity, source hash and original-row checks. | The source of each fact is reproducible. | [Evidence adapter](../../backend/api_service/evidence.py) |
| Refund, apology and referral | Compare promised and delivered dates, delivery state, POD checks, guide and rate-card inputs. | The same verified case receives a consistent remedy or an explicit abstention. | [Assessment](../../backend/api_service/app.py), [rates](../../backend/api_service/rates.py) |
| Holiday, re-delivery and corporate approval | Apply calendar and rate exclusions, known attempt limits, and logged account counts plus the current complaint. | Agents can explain fees and escalation while acknowledging missing evidence. | [Assessment](../../backend/api_service/app.py), [calendar](../../backend/api_service/public_holidays.py), [corporate](../../backend/api_service/corporate.py) |
| Citation and session integrity | Accept supported source locators and verify selection again on follow-up. Use compare-and-swap for session updates. | Prevents stale citations, cross-order references and lost conversation turns. | [Evidence adapter](../../backend/api_service/evidence.py), [store](../../backend/api_service/store.py) |

### 6.2 Where a model is used

| Model role | Input and bounded output | Effect on the decision | Code |
| --- | --- | --- | --- |
| Offline image extraction | POD and rate-card images go to a vision model. Code parses, confidence marks, validates and caches its observations. | Extracted facts become evidence after checks. Uncertain fields remain partial. | [Extractor](../../backend/unstructured/extract_images.py), [POD](../../backend/unstructured/pod.py) |
| Optional intent tie-breaker | An uncertain complaint-versus-enquiry text is privacy-guarded and classified as `COMPLAINT` or `ENQUIRY`. Recognised policy overrides and clear enquiry cases use deterministic guards. | An explicit `ENQUIRY` may block a lookup. An unavailable or undecided model leaves the uncertain input on the complaint path. | [Gate](../../backend/api_service/gate.py), [service](../../backend/api_service/service.py) |
| Optional follow-up wording | The model receives an allowed outcome label and returns `A` or `B` to select reviewed text. | The application selects a saved decision first. The model does not calculate amounts or choose approvals. | [Answer](../../backend/api_service/answer.py), [follow-up route](../../backend/api_service/app.py) |
| Optional GPS wording | The model selects one of three reviewed sentence patterns. Code fills in measured time, speed and ping counts. | It changes presentation of verified facts. It does not calculate the GPS observations. | [Answer](../../backend/api_service/answer.py), [GPS](../../backend/api_service/gps.py) |
| Optional embeddings | Hosted model embeds masked text, or a local TF-IDF model creates vectors. | Ranking can change which eligible text appears first. It cannot choose an order or change the rules. | [Vector index](../../backend/unstructured/vector_index.py), [search](../../backend/unstructured/search.py) |

The optional enquiry classifier is the **LLM tie-breaker**. There is no LLM tie-breaker for V1/V2 identity or policy outcomes. The assistant returns a limitation, asks for confirmation, or abstains when required evidence is unavailable. [Gate](../../backend/api_service/gate.py) · [service](../../backend/api_service/service.py) · [assessment](../../backend/api_service/app.py)

**Example:**

- `“For order 30561, could you explain why I stayed home all morning and nobody rang the bell. Please look into this.”`
- `“I am worried about order 30561. Please confirm whether it is due tomorrow.”`

## 7. RAG flows in detail

### 7.1 Offline evidence preparation

| Step | Input → output | Why it matters | Code |
| --- | --- | --- | --- |
| 1. Parse text | Complaint `.txt` files and workbook Resolution Guide → `emails.jsonl`, `policy_chunks.jsonl`, `manifest.json`. | Source references and row/character locations survive parsing. | [Ingest](../../backend/unstructured/ingest.py), [emails](../../backend/unstructured/emails.py), [policy](../../backend/unstructured/policy.py) |
| 2. Extract images | POD JPG files and rate-card image → `pod_records.jsonl`, `rate_cards.jsonl`, `image_manifest.json`. | Vision runs ahead of user requests. Confidence, SQL comparison and image hashes make observations reviewable. | [Extractor](../../backend/unstructured/extract_images.py), [POD](../../backend/unstructured/pod.py) |
| 3. Build search index | Email and guide natural units → guarded text, SQLite metadata and cached vectors, FAISS index. | The index has a source fingerprint. A query uses the same embedding model and can detect source or index changes. | [Index](../../backend/unstructured/vector_index.py), [builder](../../backend/unstructured/build_index.py) |

POD and rate-card images are extracted into structured evidence. The FAISS text index covers **emails and guide rows**, using text chunks derived from those sources. SQL, GPS, POD and rate data are obtained through their dedicated lookup paths at request time. [Index](../../backend/unstructured/vector_index.py) · [evidence adapter](../../backend/api_service/evidence.py) · [rates](../../backend/api_service/rates.py)

### 7.2 Live complaint retrieval and assessment

| Step | Request-time behaviour | Failure or ambiguity handling | Code |
| --- | --- | --- | --- |
| 1. Intake | Validate email date, refuse policy overrides and clear non-complaint lookups, classify complaint, extract safe structured claims. | Missing order produces a clarification. Uncertain enquiry intent can use the optional model gate. | [Service](../../backend/api_service/service.py), [gate](../../backend/api_service/gate.py) |
| 2. Order lookup | Find date-eligible SQL candidates by number and V1/V2 identity. | The agent chooses among eligible ambiguous candidates. Selection is revalidated before reading order details. | [Provider](../../backend/api_service/sql_provider.py), [API](../../backend/api_service/app.py) |
| 3. Source gathering | Read the latest SQL delivery, same-driver GPS, POD, exact guide row, related emails, rate inputs and relevant corporate history. | Cards say found, partial, absent or failed. A missing source does not turn into a guessed fact. | [API](../../backend/api_service/app.py), [evidence](../../backend/api_service/evidence.py), [rates](../../backend/api_service/rates.py) |
| 4. Eligibility before ranking | Take the newest five number-matching emails, then filter by verified composite identity and recheck their manifest, original text and cited character offsets. This early limit can hide eligible older emails; see section 9.2. | A bare shared number cannot borrow a V1 email for V2 or vice versa. | [Evidence adapter](../../backend/api_service/evidence.py) |
| 5. Optional re-ranking | Use an allowed category phrase to query the matching vector index and sort already verified related-email citations. Standalone search can also fuse lexical and vector rankings by RRF. | Index absence or an embedding failure preserves the exact verified order. The live guide path uses exact category lookup. | [Evidence adapter](../../backend/api_service/evidence.py), [search](../../backend/unstructured/search.py) |
| 6. Decide and cite | Compare retrieved facts and claims, apply guide rules and compute permitted amounts, approval and referrals. Number citations and attach limitations/conflicts. | Unsupported recommendations remain empty and the response gives a reason. | [Assessment](../../backend/api_service/app.py), [evidence](../../backend/api_service/evidence.py) |
| 7. Follow up and recover | Answer evidence-specific questions from saved cards and decision questions using approved wording. Save sanitised workflow state in SQLite. | Recovery uses the saved snapshot. A changed source or concurrent update returns a conflict when a new selection or turn is attempted. | [API](../../backend/api_service/app.py), [answer](../../backend/api_service/answer.py), [store](../../backend/api_service/store.py) |

This is **retrieval-augmented decision support**. Retrieval provides bounded, cited inputs; code chooses the resolution; an optional LLM selects among reviewed phrases. The result can recommend a refund, referral, apology, re-delivery or rejection, and the agent remains responsible for taking any operational action. [Assessment](../../backend/api_service/app.py) · [answer](../../backend/api_service/answer.py)

### 7.3 Independent weekly reporting path

Weekly Insights reads deduplicated canonical cases and MySQL aggregate views for a selected Monday–Sunday Singapore week. It publishes counts, driver and zone breakdowns, unknown attribution, guide/approval gaps and a 12-week trend. The model-spend tile separately reads the published JSONL spend log. Its complaint counts do not come from the search index or new triage sessions. [Weekly source](../../backend/api_service/weekly.py) · [database views](../../database/case_log_migration.sql) · [weekly page](../../frontend/src/pages/WeeklyPage.jsx)

## 8. Operational boundaries and verification

| Boundary | Implemented behaviour | Code |
| --- | --- | --- |
| Privacy | Keep original complaint text out of saved sessions. Mask vector input and optional model-gate input. Candidate cards hide identifying customer details before an agent selects an order. | [Service](../../backend/api_service/service.py), [masking](../../backend/unstructured/masking.py), [vector index](../../backend/unstructured/vector_index.py) |
| Resource and spend bounds | Limit image and artifact sizes, candidate counts, query time and model output. Cache repeated vision work and embeddings. Log token usage and estimated cost. | [Evidence](../../backend/api_service/evidence.py), [vector index](../../backend/unstructured/vector_index.py), [extractor](../../backend/unstructured/extract_images.py), [answer](../../backend/api_service/answer.py) |
| Persistence | Retain MySQL and both SQLite files along with the JSONL evidence, manifests, source package and FAISS files. | [Migration](../../database/case_log_migration.sql), [session store](../../backend/api_service/store.py), [index](../../backend/unstructured/vector_index.py) |
| Evaluation | API tests cover orders, guards, evidence, policy, sessions and weekly results. Unstructured tests exercise parsing, image handling, search and index failure modes. | [API tests](../../backend/api_service/tests/test_api.py), [unstructured tests](../../backend/unstructured/tests/test_search_and_evals.py), [evaluation cases](../../evals/golden_cases.md) |

The available email corpus has an additional practical limit. The live related-email adapter requires an explicitly qualified V1/V2 identity in each source email, and the supplied 90 emails contain no such qualified references, according to the [unstructured inventory](../../backend/unstructured/README.md). This makes the re-ranking capability implemented and testable while the current live dataset commonly reports no verified related email. The operator should present that absence as a data finding. [Evidence adapter](../../backend/api_service/evidence.py)


## 9. RAG suitability, findings and recommendations

### 9.1 Overall assessment

The application fits **retrieval-augmented decision support with deterministic business rules**. Exact SQL identity checks, multimodal evidence extraction, cited source verification and controlled decisions provide clear value. The additional benefit from semantic ranking and model-selected wording still needs measurement against a simpler baseline.

| Capability | Assessment | Recommendation |
| --- | --- | --- |
| Order identity and eligibility | Composite IDs, creation dates and human confirmation suit the reused V1/V2 order numbers. | Retain exact SQL matching and agent confirmation. |
| POD and rate-card extraction | Vision converts image content into fields that the application can validate and cite. Caching reduces repeated calls. | Retain cached extraction, field confidence and SQL corroboration. Keep uncertainty visible. |
| Policy application | Exact category lookup is proportionate to the current 12 guide chunks. Financial rules benefit from reproducible calculations. | Retain deterministic assessment and make the policy representation easier to maintain. |
| Related-email retrieval | Relevant historical correspondence could help an agent, but the published 90 emails contain zero explicit system hints. | Improve verified email-to-order links before investing further in ranking. |
| Conversational answers | The saved case already contains facts that can answer specific questions. Current keyword routing and short templates expose only part of that information. | Improve answers about the approver, reasons, missing evidence and next action first. |
| Weekly reporting | Cleaned case records and SQL aggregates directly support the management questions. | Retain the SQL reporting path and visible counting definitions. |

The strengths include manifest and source-hash verification, exact locators, explicit partial/absent/failed evidence, candidate revalidation and session compare-and-swap. These controls support explainable decisions and reliable recovery. [Evidence](../../backend/api_service/evidence.py) · [SQL provider](../../backend/api_service/sql_provider.py) · [session store](../../backend/api_service/store.py)

### 9.2 Implementation findings and proposed changes

The recommendations below are proposed engineering work. **Priority 1** addresses answer usefulness or retrieval correctness. **Priority 2** addresses maintainability and measurable value.

| ID | Finding and consequence | Recommended change | Acceptance check | Priority |
| --- | --- | --- | --- | --- |
| R1 | Related emails must explicitly name the system and order. All 90 published emails lack a system hint, so live related-email retrieval cannot exercise its intended value on this corpus. | Add a reviewed mapping from email source ID to composite order ID, retaining the evidence, source version and reviewer decision. Use order dates to eliminate impossible candidates. Require confirmation where several remain eligible. Keep unresolved mappings visible. | Correctly linked examples retrieve their evidence. Ambiguous, mismatched and stale mappings remain excluded. Measure verified-link coverage. | 1 |
| R2 | Related-email lookup takes the newest five number matches before validating V1/V2 identity. Five ineligible messages can hide an eligible sixth message. | Apply composite identity and source-integrity checks across the eligible pool before ranking and the final top-k limit. For a larger corpus, move verified identity filtering into indexed metadata queries. | A valid older email remains retrievable when at least five newer emails share the number but have a different or unresolved identity. | 1 |
| R3 | Follow-up routing maps apology, refund and referral to reviewed answers. Re-delivery and rejection fall through to abstention, while an approval question may receive a generic reminder. | Resolve supported question intents against saved recommendation fields, approval fields and cited evidence. Add explicit answers for approver, approval reason, action rationale, missing evidence and next step for every supported outcome. | Each displayed action has a useful explanation. Approval answers identify Head of CX when required and cite the account/rule evidence. Unknown questions continue to abstain. | 1 |
| R4 | The model selects A/B outcome wording and A/B/C GPS templates. This adds latency, cost and a dependency for limited stylistic value. | Use reviewed deterministic wording by default. Keep optional generation as an evaluated extension for tasks such as a concise case summary or tailored reply using allowlisted evidence. Verify factual support before adopting generated text. | Baseline wording retains correct amounts, dates, approvals and limitations. Any proposed generation improves human-rated usefulness enough to justify its measured latency and cost. | 2 |
| R5 | The late-delivery assessment depends on an exact Resolution Guide sentence. An editorial change can disable a recognised rule. | Introduce a versioned structured rule representation with stable rule IDs, thresholds, required facts, action and approval conditions. Keep the original workbook citation and require review when meaning changes. | A wording-only edit preserves the decision. A changed threshold requires an explicit rule version and boundary tests. Missing or incompatible rules produce a visible limitation. | 2 |
| R6 | Existing functional tests verify behaviour, but incremental business benefit from embeddings and re-ranking is unproven. | Compare exact/keyword retrieval, local TF-IDF and hosted embeddings on the same held-out questions and verified corpus. Include a separate check of optional answer generation. | Report retrieval relevance, final decision correctness, abstention, latency and model cost for each variant. Adopt added complexity when it improves useful outcomes. | 2 |

R1 and R2 follow the current related-email adapter and search ordering. R3 and R4 follow the session-message routing and answer templates. R5 follows the exact-string policy check. [Evidence adapter](../../backend/api_service/evidence.py) · [search](../../backend/unstructured/search.py) · [follow-up route](../../backend/api_service/app.py) · [answer templates](../../backend/api_service/answer.py)

### 9.3 Recommended delivery sequence and evaluation

| Order | Work | Reason |
| --- | --- | --- |
| 1 | Implement R3 and fix R2 with focused regression cases. | These changes improve observable answer completeness and prevent avoidable retrieval misses. |
| 2 | Establish verified correspondence mappings under R1. | Re-ranking needs a pool of eligible evidence to demonstrate value. |
| 3 | Extract structured policy rules under R5 and adopt the deterministic wording baseline in R4. | Reduces wording sensitivity and establishes a measurable baseline. |
| 4 | Run R6 and decide whether additional semantic retrieval or generation is justified. | The decision should follow measured benefit on representative cases. |

Use previously unseen complaint paraphrases and questions covering shared IDs, late delivery, missing POD, conflicting evidence, approval, re-delivery and unsupported requests. Hold the rule version and evidence snapshot constant across variants. Keep a relevance-labelled retrieval set and a separate set with expected business decisions.

| Measure | What to record |
| --- | --- |
| Retrieval relevance | Recall@k and the rank of the first relevant, identity-verified source. |
| Decision correctness | Correct resolution, amount, approval and supporting citations. Record incorrect confident answers separately. |
| Useful abstention | Cases where required evidence is missing versus answerable cases that unnecessarily abstain. |
| Follow-up usefulness | Whether the response answers the specific question and preserves the saved case facts. |
| Operational cost | Median and p95 latency, calls, tokens and cost per completed case. |

### 9.4 Assessment evidence and presentation wording

The review inspected the current implementation and counted the published corpus as **90 emails, zero system hints and 12 guide chunks**. It ran **39 existing tests**, all passing with external calls blocked, across evidence, online-search fallback, corporate/follow-up behaviour and unstructured search. These checks support the implementation assessment. End-to-end business accuracy and comparative retrieval benefit remain to be measured. [Evidence tests](../../backend/api_service/tests/test_evidence.py) · [search integration tests](../../backend/api_service/tests/test_online_search.py) · [follow-up tests](../../backend/api_service/tests/test_triage_followups.py) · [retrieval tests](../../backend/unstructured/tests/test_search_and_evals.py)

Suggested presentation wording is **“A multimodal complaint-triage assistant that retrieves cited evidence and applies controlled business rules, with optional semantic search.”** The strongest demonstrated benefits are evidence integration, traceability and consistent recommendations. The evaluation above can establish the additional value of semantic ranking and generated explanations.

## 10. Version history

| Version | Date | Change |
| --- | --- | --- |
| 1.1 | 25 November 2026 | Added RAG suitability assessment, six findings, prioritised recommendations, acceptance checks and an evaluation plan. Clarified the current top-k-before-identity-filter behaviour. |
| 1.0 | 25 November 2026 | Documented the five application layers, deterministic and model boundaries, and offline/live retrieval flows. |
