# Handoff

- **Date-Timestamp**: 2026-11-19 18:44
- **From**: Wai Hong (E)
- **To**: 
    - Ralph (A)
    - Jeffrey Kong (D)
    - John Phang (C)
- **Topic**:

## Scope
Verified seed import of MySQL database dump. Performed rerun check, confirming second run is idempotent.

Command:
docker compose exec -T mysql mysql -uroot -pcapstone -D merlion_express -e "SELECT 'drivers' AS table_name, COUNT(*) AS row_count FROM drivers UNION ALL SELECT 'orders', COUNT(*) FROM orders UNION ALL SELECT 'deliveries', COUNT(*) FROM deliveries;"

Result:
mysql: [Warning] Using a password on the command line interface can be insecure.
table_name      row_count
drivers 40
orders  25833
deliveries      24802

Obtained from Ralph unstructured data extracted from image source
GPS records: 60,000
emails: 90
POD images: 80

Performed 5 case smoke test for complaint API with no live MySQL, model or client-data calls:
.\.venv\Scripts\python.exe -m evals.complaint_api_starter

Checks for:
ambiguous order → returns two candidate orders and citations;
no matching record → returns not_found;
policy override request → returns a deterministic refusal without calling the provider;
missing order reference → returns an ambiguity/clarification path;
follow-up and recovery → saves a session, sends a follow-up message, retrieves the stored session, and confirms the result survived recovery without another provider call.

Run 
.\.venv\Scripts\python.exe -m evals.complaint_api_http_runner

Expected evidence: starter 5 PASS; HTTP synthetic suite 19 PASS, 0 FAIL, 7 SKIP
Results:
{'PASS': 19, 'FAIL': 0,'SKIP': 7} Without MySQL

Expected evidence: all 26 cases run
Results:
{'PASS': 26} With MySQL

Static review completed against John’s HTTP-01–03 handoff. 

## Results

| Handoff requirement | What to inspect in the runner | Current review result |
|---|---|---|
| Load C’s 26 step/expect cases | `main()` reads `evals/complaint_api_http_cases.json` and loops through `['cases']` | Present |
| Synthetic cases run without MySQL | `run_case()` uses `SyntheticProvider()` unless `requires == 'sql'` | Present |
| SQL cases are skipped when unavailable | `requires == 'sql'` returns `SKIP` when `--with-sql` is absent or provider errors | Present |
| SQL preflight uses `scripts.check_sql_provider` | Search for an import/call to that script | **Gap:** runner probes `MySqlProvider()` directly; it does not run the prescribed preflight script |
| `complaint` action | `client.post('/api/complaints', ...)` | Present |
| `message` action | `POST /api/sessions/{id}/messages` and target resolution | Present |
| `recover` action | Confirm it issues a session GET | Present indirectly: any action other than `complaint`, `message`, or `restart` becomes a GET. Consider making `recover` explicit for readability/safety. |
| `restart` action preserves session data | Verify it closes the client, rebuilds the app using the same `temp.name/sessions.db`, and reuses the same provider | Present |
| `$session_id` and `$first` targets | Inspect `resolve_target()` and state updates after responses | Present |
| Provider-call delta assertions | Inspect `CountingProvider` and `check()` | Present |
| HTTP/status/error/guardrail assertions | Inspect `check()` | Present |
| Candidate/citation/evidence/recommendation/clarification assertions | Inspect `check()` | Present |
| Privacy checks | Look for `text_absent` and `messages_withheld` | Present |
| Separate PASS/FAIL/SKIP results | Inspect `main()` tally and output | Present |
| Exit non-zero only on failures | Inspect final return line | Present |

## Summary
The interim runner supports the supplied schema, synthetic/SQL routing, truthful skips, session-target references, provider-call assertions, restart recovery, and PASS/FAIL/SKIP summaries. Two maintainability/conformance gaps remain: check_sql_provider is not invoked as the stated SQL preflight, and recover is implicit rather than an explicit recognised action. Runtime results must be recorded separately after the local environment is repaired.



## Next Step
| S/N | Name | Task |
| --: | --- | --- |
| 1 | Dev E/Wai Hong | MySQL preflight requirement is not literally implemented: the runner checks MySqlProvider().resolve('') instead of invoking python -m scripts.check_sql_provider |
| 2 | Dev E/Wai Hong | Verify "recover" action is handled by a fallback else branch, rather than an explicit elif action == 'recover'. It works for the current schema, but explicit handling would make invalid action names fail clearly instead of silently becoming a recovery GET. |
| 3 | Dev C/John | MySQL database seeding. |