"""Run-log page tests: only allow-listed fields reach the page, and personal data never does."""
import contextlib
import io
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from backend.unstructured import run_log

SECRETS = ["Jane Tan", "jane.tan@example.com", "91234567", "12 Bedok North Drive", "deadbeef" * 8, "pod:v1:20095"]


class RunLogTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.out = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write_logs(self):
        """Write small logs that hide personal data in fields the page must never copy."""
        (self.out / "emails.jsonl").write_text("{}\n", encoding="utf-8")
        (self.out / "pod_records.jsonl").write_text("{}\n", encoding="utf-8")
        (self.out / "manifest.json").write_text(json.dumps({
            "run_at": "2026-11-20T02:47:57+00:00", "parsers": {"emails": "emails-1.0", "policy": "policy-1.1"},
            "summary": {"emails": {"files": 2, "status": {"ok": 2}, "category": {"late": 2},
                                   "with_order_number": 1, "corporate": 0, "pii_detected": {"phone": 1}},
                        "policy": {"files": 1, "chunks": 12, "status": {"ok": 1}}},
            "files": [{"ref": "data/x/Jane Tan.txt", "sha256": "deadbeef" * 8, "status": "ok",
                       "issues": [{"code": "SOURCE_MISSING", "message": "Jane Tan jane.tan@example.com 91234567"}]}],
        }), encoding="utf-8")
        (self.out / "image_manifest.json").write_text(json.dumps({
            "run_at": "2026-11-17T01:38:01+00:00", "prompts": {"pod": "pod-v1", "ratecard": "ratecard-v1"},
            "summary": {"model": "gpt-4o-mini",
                        "pod": {"images": 1, "status": {"ok": 1}, "all_key_fields_match_sql": 1,
                                "flags": {"cod_conflict_with_sql": 1}},
                        "ratecard": {"images": 1, "status": {"partial": 1}, "effective_from": ["2026-04-01"]}},
            "files": [{"source_id": "pod:v1:20095", "issues": [{"code": "SURCHARGE_SIGN_MISSING",
                                                              "message": "12 Bedok North Drive"}]}],
        }), encoding="utf-8")
        (self.out / "spend_log.jsonl").write_text("\n".join(json.dumps(r) for r in [
            {"run_at": "2026-11-16T07:24:18+00:00", "tool": "extract_images", "model": "gpt-4o-mini",
             "paid_calls": 2, "cache_hits": 0, "prompt_tokens": 1000, "completion_tokens": 10, "est_cost_usd": 0.25},
            {"run_at": "2026-11-20T02:48:00+00:00", "tool": "build_index", "model": "local-tfidf-chargram-v1",
             "paid_calls": 1, "cache_hits": 1, "prompt_tokens": 0, "completion_tokens": 0, "est_cost_usd": None},
        ]) + "\n", encoding="utf-8")
        (self.out / "telemetry.jsonl").write_text("\n".join(json.dumps(r) for r in [
            {"ts": "2026-11-20T03:00:00+00:00", "tool": "search_policy", "status": "found", "latency_ms": 20,
             "query": "Jane Tan 91234567", "source_id": "pod:v1:20095"},
            {"ts": "2026-11-20T03:01:00+00:00", "tool": "pod_extract", "status": "ok", "latency_ms": 900,
             "prompt_tokens": 100, "completion_tokens": 5, "cost_usd": 0.01, "error": "jane.tan@example.com"},
            {"ts": "2026-11-20T03:02:00+00:00", "tool": "embed_index", "status": "failed", "latency_ms": 50,
             "error": "HTTP_429"},
            {"ts": "2026-11-20T03:03:00+00:00", "tool": "search_emails", "status": "failed", "latency_ms": 5,
             "error": "Jane Tan not found at 12 Bedok North Drive"},
        ]) + "\n", encoding="utf-8")

    def build(self):
        return run_log.build(self.out, now=datetime(2026, 11, 20, 6, 0, tzinfo=timezone.utc))

    def test_page_has_counts_dates_and_costs(self):
        self.write_logs()
        page = self.build()
        self.assertIn("2026-11-20 14:00 SGT", page)
        self.assertIn("| `emails.jsonl` |", page)
        self.assertIn("2 emails: ok 2", page)
        self.assertIn("key fields match the database 1 of 1", page)
        self.assertIn("**Total: US$0.2500 of the US$50 team budget (0.50%).**", page)
        self.assertIn("| `cod_conflict_with_sql` | 1 photo |", page)
        self.assertIn("| `SURCHARGE_SIGN_MISSING` | 1 file |", page)
        self.assertIn("| `search_policy` | 1 | found 1 | — | 20 |", page)
        self.assertIn("| `embed_index` | 1 | failed 1 | `HTTP_429` 1 |", page)
        self.assertIn("- `HTTP_429`: the team AI key had no credit left", page)

    def test_personal_data_in_logs_never_reaches_the_page(self):
        self.write_logs()
        page = self.build()
        for secret in SECRETS:
            self.assertNotIn(secret, page)
        self.assertEqual(run_log.leaks(page), [])

    def test_missing_logs_say_not_built_yet(self):
        page = self.build()
        self.assertIn("not built yet", page)
        self.assertIn("No tool activity logged yet.", page)
        self.assertEqual(run_log.leaks(page), [])

    def test_leak_check_blocks_writing(self):
        self.write_logs()
        page_path = self.out / "page.md"
        original = run_log.build
        run_log.build = lambda *_a, **_k: "contact jane.tan@example.com or 9123 4567"
        try:
            with contextlib.redirect_stderr(io.StringIO()):
                code = run_log.main(["--out-dir", str(self.out), "--page", str(page_path)])
        finally:
            run_log.build = original
        self.assertEqual(code, 1)
        self.assertFalse(page_path.exists())

    def test_main_writes_the_page(self):
        self.write_logs()
        page_path = self.out / "docs" / "A_run_log.md"
        with contextlib.redirect_stdout(io.StringIO()):
            code = run_log.main(["--out-dir", str(self.out), "--page", str(page_path)])
        self.assertEqual(code, 0)
        self.assertIn("how each file was made", page_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
