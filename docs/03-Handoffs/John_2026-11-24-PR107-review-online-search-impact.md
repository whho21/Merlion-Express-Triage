# Handoff

- **Date-Timestamp**: 2026-11-24 12:22
- **From**: John Phang (C)
- **To**:
    - Ralph (A — PR #107 author, search and embedding ownership)
    - Ho Wai Hong (E — live demo runs and venue checks)
    - Jenn Fang (B — spend and weekly figures, for information)
    - Jeffrey Kong (D — UI follow-ups and demo script, for information)
- **Topic**: Review of PR [#107](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/107) (search uses the paid OpenAI embedding model) — findings, live-venue impact, degradation traps, recommendation

## Scope

Frontend and backend behaviour review of PR [#107](https://github.com/fde-sctp-aieng-FT-Cohort1/team2_merlion_express/pull/107) `feature/ralph-A-online-search` (commit `e6732a3`, 15 files, +327/−45; base auto-updated to `main` `39cc74c`, state `MERGEABLE / CLEAN`). **No code was changed by this review.**

Checks run on this laptop on the PR head, in a clean worktree:

| Check | Result |
|---|---|
| New tests (7: 4 in `test_online_search.py`, 3 in `test_vector_index.py`) | Pass, no network (transport patched) |
| Full suite `pytest backend -q` | 343 passed, 126 subtests; 2 failures |
| Same 2 failures on `main` | Yes — `test_image_route.py::test_cited_image_serves_and_uncited_refs_are_refused`, `test_issue46.py::test_demo_email_warns_and_recommends_reject` (pre-existing, identical on `main`) |
| `faiss-cpu` | 1.16.0 installed here, so the online tests execute rather than skip |
| Merge conflicts with current `main` (`39cc74c`) | None; changed files do not overlap PRs #104/#105/#106 |

The PR is sound at the unit level. The findings below are about **where the new paid call sits in the request path**, not about the coding of it.

## Findings

1. **Online embeddings are now the default.** `vector_index.make_embedder` chooses `llm.DEFAULT_EMBED_MODEL` (`text-embedding-3-small`) whenever an API key exists, and the free local TF-IDF only when there is no key or `A_EMBED_MODEL=local-tfidf-chargram-v1` (`backend/unstructured/vector_index.py`). `build_index` inherits this, so the first rebuild on any laptop after merge is a paid send of masked text.

2. **The live query runs inside the evidence bundle.** `evidence.py::_emails` re-ranks verified related-email citations through `search_emails(mode='vector')` → `query_embedder` → `llm.embed_texts(timeout=3.0, max_attempts=1)`. That code executes inside `evidence_service.gather(...)`, which `app.py` runs through `calls.resolve(EvidenceCall(), '', timeout, tool='evidence')` on the shared 5-second `BoundedCalls` budget (`create_app(timeout=5)`).

3. **A stacked slow path loses the whole evidence bundle, not one card.** On `DependencyError(timeout=True)` the `except Exception:` in `add_evidence` (`app.py`) appends “Cached evidence could not be checked; no resolution can be recommended.” and discards POD, policy, COD/damage remarks, late-detection and conflicts — even the cards that had already completed inside `gather`. The complaint still returns `200`; it simply has no recommendation.

4. **The paid query fires on triage, not on answers.** `add_evidence` is called on (a) complaint submit when a single order is resolved (`app.py:800–802`), (b) a reply that resolves an order (`app.py:881–883`), and (c) the first candidate selection (`app.py:991–993`). A plain follow-up question does not gather evidence (`if body.selected_candidate and needs_evidence`), so “Why this recommendation?” stays as cheap as before.

5. **The same category phrase is re-embedded on every complaint.** The query is a constant per category (`search.category_query`: `late`, `where is my parcel`, …) yet no in-process cache exists, so every complaint with verified related emails pays latency and a few tokens for text it already sent.

6. **Failure handling inside the call is graceful.** An embed error becomes `VectorUnavailable('EMBED_<code>')`, is caught in `_emails`, and the exact citation order is kept; a failed live query is logged as an `embed_query` row with `paid_calls: 0 / failed_calls: 1`. Only the outer bundle timeout is destructive.

7. **Model/index compatibility is preserved.** `query_embedder` picks the embedder that matches the index metadata, so laptops still holding a local index keep ranking locally until they rebuild — no crash, no silent model mix. Health’s renamed `index_available()` is consistent: the only two call sites were `evidence.py` and `app.py`, and no test or script referenced the old name.

8. **Privacy posture is unchanged.** Only the allowlisted category phrase leaves the machine for search, and `privacy_guard()` still runs inside the embedder immediately before the request. The complaint text is never sent; the gate’s masked-text send and the answer’s label-only send are untouched by this PR.

9. **Spend accounting is correct but incomplete.** `embed_query` and failed queries are logged; a build is logged once by `build_index`; `run_log` now adds index cost and knows `guardrail`. The PR body’s note that `answer` rows log `paid_calls: 0` is accurate — the small fix for it (`e82287f`, “Count successful answer calls as paid runs”) **is not in `main`**; it was a local-only commit lost when the branch was fast-forwarded. The Model-spend “calls” figure will stay low until it is re-landed.

10. **Documentation governance drift.** The PR edits `docs/02-Design/api-catalog_v1.3.md` in place instead of bumping the version and archiving per the catalog convention, and `.env.example` quotes “~US$0.0005 per full index build” while the ledger row records US$0.0001 for 101 of 102 chunks (the difference is the embedding cache). Minor, but the numbers should agree.

## Impact analysis

### Live venue testing — network

The demo is Fri 27 Nov 09:00–13:00 at NTU@one-north SR90; venue Wi-Fi is the least predictable dependency in the stack.

| Scenario | Current behaviour | Visible effect |
|---|---|---|
| Online index built, network ~100 ms | Ranking within ~0.2 s | None; best-quality ordering |
| Embed endpoint slow but reachable (≤3 s) | One attempt cut at 3 s, exact order kept | Complaint slower by up to 3 s; no error |
| Embed hits 3 s **and** local work is slow (cold index load, loaded laptop) | Evidence bundle exceeds 5 s | “No resolution can be recommended”; POD/policy cards absent |
| Network blocked by a captive portal / firewall | `LLMError(NETWORK)` → exact order | No error, but silent quality loss and a failed `embed_query` spend row |
| SSL certificate store missing (macOS framework Python) | Same failure as above | Previously hit on this repo; re-test after any Python/venv change |
| Demo laptop keeps its local index | No network at all | Instant, free, deterministic ordering |

The failure is therefore **not an outage** — the app always answers. It is a **quality cliff** that appears exactly when the room’s network is bad, and it currently takes the recommendation with it (finding 3), which is the part an audience notices.

### Model choice

| Call | Model | Cost shape | Behaviour on failure |
|---|---|---|---|
| Search query | `text-embedding-3-small` (US$0.02/M tokens) | a few tokens per complaint; rounds to US$0.000000 | exact order | 
| Intent gate | `CAPSTONE_ANSWER_MODEL` (`gpt-4o-mini`) | ~70 in / 2 out tokens | fail-open (proceeds) |
| Answer phrasing | `CAPSTONE_ANSWER_MODEL` (`gpt-4o-mini`) | ~25 in / 1 out tokens | deterministic phrase |

The choice is appropriate: `text-embedding-3-small` is the cheapest reliable embedding model, and A’s 90/90 category check on real emails supports the switch; the answer/gate models are unchanged by this PR. The exposure is not price but **shared-key health**: all three calls use the same team key, so a credit exhaustion, 429 or provider incident degrades search, gate and phrasing together. Two of the three degrade safely; search’s degradation is the one that can cascade into the evidence timeout.

### Long complaint emails

- **Search is immune to email length.** The embed query is the category phrase, never the email.
- **The gate truncates after masking.** `gate.py` applies `privacy_guard()` and then `guarded[:4000]` — so no PII risk from cutting mid-name, but the tail of a long email is invisible to the intent model. A very long email whose operative complaint sentence sits after character 4,000 can read as an enquiry; the gate only consults the model when the keyword stage is `uncertain`, and an `ENQUIRY` verdict refuses the complaint. That is a false-refusal trap that grows with email length.
- **Service-side parsing is unaffected** (regex on structured tokens), but long pastes still run through paste hygiene and masking, so tests with the longest real emails are worth including in the venue dress rehearsal.

### Degradation pitfalls and traps

| # | Trap | Trigger | What the agent sees | Honest? |
|---|---|---|---|---|
| 1 | Evidence bundle timeout | slow embed + slow local work | no recommendation, limitation text | yes, but looks like a rule failure |
| 2 | Silent ranking loss | embed network error | correct answer, worse email order | no signal in the UI |
| 3 | Mixed index models across laptops | one laptop rebuilt online, another still local | different related-email order for the same case | not visible |
| 4 | Uninformed paid rebuild | anyone runs `build_index` after merge | masked text sent, small charge, index flips model | only in spend log |
| 5 | Gate false refusal on long email | text >4,000 guarded chars with a late complaint sentence | complaint refused as an enquiry | refusal cites Q40, but the case was real |
| 6 | Gate fail-open | network/key failure at the uncertain stage | possible enquiry triaged as a complaint | by design |
| 7 | Answer call count stuck at 0 | lost `e82287f` fix | Model-spend “calls” understated | ledger already notes it |
| 8 | Model-spend totals per laptop | per-laptop logs | tile/ledger totals differ by machine | documented |

## Recommended solution

1. **Memoise the category query embedding.** Cache the vector by `(index fingerprint, model, category)` inside `query_embedder`/`make_embedder` (`backend/unstructured/vector_index.py`). Effect: at most one paid query per category per index per process, one 3 s worst case at first use, and the per-complaint network dependency disappears for the rest of the demo. Tests: repeated categories → one `embed_query` call; spend log unchanged after the first.

2. **Take re-ranking out of the evidence critical path.** Split `_emails` into “return exact-order citations” and “re-rank(citations)”; call the re-rank in `app.py` after the bundle is stored, in its own `try/except`. A slow or failing embed can then never cost POD, policy, COD/damage remarks or late-detection.

3. **Keep the timeouts as tested constants, not `.env` knobs.** The 5 s evidence bound is a UX contract and the 3 s/1-attempt gate and answer bounds are failure-mode decisions; parameterising them invites a demo laptop that hangs instead of degrading, and the launcher’s env-consistency check would force every laptop to adopt the new keys. If venue testing demands one tunable, allow a single commented `A_EMBED_QUERY_TIMEOUT_S`, default 1.5 s, clamped in code to 0.5–3.0, with a test for the clamp.

4. **Adopt a two-mode demo plan.** Default: online index, rebuilt once on the demo laptop before Friday, endpoint probed once (`build_index` run + one live complaint) to warm TLS. Offline fallback, rehearsed: set `A_EMBED_MODEL=local-tfidf-chargram-v1` and rebuild (free, instant, deterministic), or simply keep the existing local index — no code change needed. Re-verify the macOS certificate setup on the demo machine.

5. **Re-land the answer call-count fix.** Cherry-pick or re-apply `e82287f` (`answer.log_spend` must set `paid_call=1`) so the Model-spend calls figure reflects answer calls; the ledger note can then be removed.

6. **Close the documentation gaps in the same change.** Bump the catalog to v1.3 with §0 history and archive v1.2; align the `.env.example` build-cost figure with the ledger; add one line to the run log that the index may be online or local.

7. **Add three regression tests** that encode the traps: (a) slow embed → POD and policy cards still returned; (b) repeated complaint → one embed call with memoisation; (c) gate with a >4,000-character email whose complaint sentence is at the end → not refused.

## Remaining

- PR #107 is otherwise ready to merge; findings 1–3 are the demo-risk items, 5–7 are cheap and independent of the merge decision.
- Ralph’s PR body asks the demo laptop to run `build_index` once after merge (~US$0.0001). Timing and model choice for that rebuild should follow the two-mode plan above.
- The pre-existing failures (`test_image_route`, `test_issue46`) remain on `main` and are unrelated to this PR; they still need an owner before the checkpoint review.

## Next Step
| S/N | Name | Task |
| --: | --- | --- |
| 1 | Ralph (A) | Decide on memoisation (recommended) and the evidence-path split; confirm whether to keep `MIN_SIMILARITY` calibration as is after the change |
| 2 | John (C) | Re-apply the `answer.log_spend` paid-call fix lost from `main`; reopen the catalog at v1.3 when the docs change lands |
| 3 | Ho Wai Hong (E) | Rehearse the two-mode demo (online index + local fallback) on venue-like Wi-Fi before Friday; confirm the offline path needs no code change |
| 4 | Jenn Fang (B) | Reconcile the Model-spend figures after the re-landed answer fix and Ralph’s `embed_query` rows |
| 5 | Jeffrey Kong (D) | Keep the follow-up chips and answer-help wording compatible with the unchanged triage path; no change expected from this PR |
