"""Write Developer A's run log as a Markdown page with NO customer data.  From the repo root:

    python -m backend.unstructured.run_log
    python -m backend.unstructured.run_log --out-dir output/unstructured --page docs/04-Testing_Evals/A_run_log.md

Reads the local logs in output/unstructured/ (git-ignored): manifest.json, image_manifest.json, spend_log.jsonl
and telemetry.jsonl. Copies ONLY allow-listed fields: counts, dates, versions, statuses, issue codes, tokens and
costs. It never copies email text, names, addresses, phone numbers, file fingerprints or record ids. As a last
guard the page is scanned for email addresses and phone-like numbers and is not written if any are found.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

SGT = timezone(timedelta(hours=8))
TEAM_BUDGET_USD = 50.0
DEFAULT_PAGE = Path("docs") / "04-Testing_Evals" / "A_run_log.md"

# Plain-English meaning of the flags and issue codes that A's code can write.
EXPLAIN = {
    "cod_conflict_with_sql": "cash on the delivery slip is different from the database",
    "remark_contradicts_signature": "the driver's remark and the signature box disagree",
    "remark_contradicts_receiver": "the driver's remark and the receiver box disagree",
    "signature_absent_verify_by_eye": "the AI saw no signature; a person should check the photo",
    "SURCHARGE_SIGN_MISSING": "a surcharge row was read without its '+' sign; the code treats it as a surcharge "
                              "from its label (the price itself is right)",
    "SOURCE_MISSING": "the input file was not there yet when the tool ran",
    "HTTP_429": "the team AI key had no credit left, so the paid model refused; search uses the free local model",
}

# Static facts about how each file is made. Dates, counts and versions are filled in from the logs.
HOW_MADE = [
    ("emails.jsonl", "python -m backend.unstructured.ingest",
     "90 complaint emails (`data/docs/complaint_emails/*.txt`)",
     "Code reads each email: sender, date, subject, order numbers, complaint type. No AI."),
    ("policy_chunks.jsonl", "python -m backend.unstructured.ingest",
     "The client's case-log Excel, tab \"Resolution Guide\"",
     "Code turns each rule row and note into one chunk, with its row number for the citation. No AI."),
    ("manifest.json", "python -m backend.unstructured.ingest",
     "The same emails and Excel",
     "One line per input file: fingerprint, parser version, OK or failed, problems found."),
    ("pod_records.jsonl", "python -m backend.unstructured.extract_images",
     "80 delivery photos (`data/images/proof_of_delivery/`)",
     "AI reads each slip once; the answer is saved. Code then checks every field against the SQL database."),
    ("rate_cards.jsonl", "python -m backend.unstructured.extract_images",
     "1 price list photo (`data/images/rate_cards/`)",
     "AI reads the price table once; the answer is saved. Code checks the prices and surcharges."),
    ("image_manifest.json", "python -m backend.unstructured.extract_images",
     "The same 81 photos",
     "One line per photo: OK, partial or failed, and which file the result went to."),
    ("index/ (search index)", "python -m backend.unstructured.build_index",
     "emails.jsonl + policy_chunks.jsonl",
     "Hides names and addresses, then builds the search index with a free local model. No paid AI."),
]

# Files the app's evidence cards fingerprint before they show a POD or Resolution Guide answer
# (backend/api_service/evidence.py).
APP_READS = ["pod_records.jsonl", "image_manifest.json", "policy_chunks.jsonl", "manifest.json"]

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<![\d.])(?:\+?65[ -]?)?[689]\d{3}[ -]?\d{4}(?![\d.])")


def _load_json(path: Path) -> Optional[Dict[str, Any]]:
    """Read a JSON file, or None if it is missing or unreadable."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _load_jsonl(path: Path) -> List[Dict[str, Any]]:
    """Read JSON lines, skipping blank or broken lines; [] if the file is missing."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    rows = []
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def _sgt(stamp: Optional[str]) -> str:
    """Turn an ISO time into 'YYYY-MM-DD HH:MM SGT', or '—' if missing or not a time."""
    if not isinstance(stamp, str):
        return "—"
    try:
        moment = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return "—"
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(SGT).strftime("%Y-%m-%d %H:%M SGT")


def _num(value: Any) -> Optional[float]:
    """Return value as a number if it is one (not a bool), else None."""
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _counts(mapping: Any) -> str:
    """Format a {name: count} dict as 'name 3, other 1' using only numeric counts."""
    if not isinstance(mapping, dict):
        return "—"
    parts = [f"{k} {int(v)}" for k, v in sorted(mapping.items()) if isinstance(k, str) and _num(v) is not None]
    return ", ".join(parts) or "—"


def _plural(count: int, word: str) -> str:
    """'1 photo', '2 photos'."""
    return f"{count} {word}" + ("" if count == 1 else "s")


def _issue_codes(files: List[Dict[str, Any]]) -> Counter:
    """Count issue codes across manifest entries (codes only, never the messages)."""
    codes: Counter = Counter()
    for entry in files:
        for issue in entry.get("issues") or []:
            code = issue.get("code") if isinstance(issue, dict) else None
            if isinstance(code, str) and re.fullmatch(r"[A-Z_]{2,60}", code):
                codes[code] += 1
    return codes


def build(out_dir: Path, now: Optional[datetime] = None) -> str:
    """Build the run-log page from the local logs in out_dir and return it as Markdown."""
    now = now or datetime.now(SGT)
    ingest = _load_json(out_dir / "manifest.json") or {}
    images = _load_json(out_dir / "image_manifest.json") or {}
    spend = _load_jsonl(out_dir / "spend_log.jsonl")
    telemetry = _load_jsonl(out_dir / "telemetry.jsonl")

    ingest_sum = ingest.get("summary") or {}
    email_sum = ingest_sum.get("emails") or {}
    policy_sum = ingest_sum.get("policy") or {}
    image_sum = images.get("summary") or {}
    pod_sum = image_sum.get("pod") or {}
    card_sum = image_sum.get("ratecard") or {}
    parsers = ingest.get("parsers") or {}
    prompts = images.get("prompts") or {}
    index_runs = [r for r in spend if r.get("tool") == "build_index"]
    image_runs = [r for r in spend if r.get("tool") == "extract_images"]
    paid_image_runs = [r for r in image_runs if (_num(r.get("paid_calls")) or 0) > 0]
    image_cost = sum(_num(r.get("est_cost_usd")) or 0 for r in image_runs)

    def built(path: str) -> bool:
        return (out_dir / path).exists()

    ingest_when = _sgt(ingest.get("run_at"))
    images_when = _sgt(images.get("run_at"))
    first_paid = _sgt(paid_image_runs[0].get("run_at")) if paid_image_runs else "—"
    index_when = _sgt(index_runs[-1].get("run_at")) if index_runs else "—"
    index_model = index_runs[-1].get("model") if index_runs else "—"
    image_model = image_sum.get("model") or "—"

    results = {
        "emails.jsonl": (f"parser `{parsers.get('emails', '—')}`", ingest_when,
                         f"{email_sum.get('files', 0)} emails: {_counts(email_sum.get('status'))}", "free"),
        "policy_chunks.jsonl": (f"parser `{parsers.get('policy', '—')}`", ingest_when,
                                f"{policy_sum.get('chunks', 0)} chunks from {policy_sum.get('files', 0)} file: "
                                f"{_counts(policy_sum.get('status'))}", "free"),
        "manifest.json": ("—", ingest_when, f"{len(ingest.get('files') or [])} lines", "free"),
        "pod_records.jsonl": (f"`{image_model}`, prompt `{prompts.get('pod', '—')}`",
                              f"first paid read {first_paid}; rebuilt from saved answers {images_when}",
                              f"{pod_sum.get('images', 0)} photos: {_counts(pod_sum.get('status'))}; "
                              f"key fields match the database {pod_sum.get('all_key_fields_match_sql', 0)} "
                              f"of {pod_sum.get('images', 0)}",
                              f"US${image_cost:.4f} for all 81 photos"),
        "rate_cards.jsonl": (f"`{image_model}`, prompt `{prompts.get('ratecard', '—')}`",
                             f"first paid read {first_paid}; rebuilt from saved answers {images_when}",
                             f"{card_sum.get('images', 0)} photo: {_counts(card_sum.get('status'))}",
                             "included above"),
        "image_manifest.json": ("—", images_when, f"{len(images.get('files') or [])} lines", "free"),
        "index/ (search index)": (f"`{index_model}`", index_when,
                                  f"rebuilt {len(index_runs)} times", "free"),
    }

    lines = [
        "# Developer A — run log: how each file was made",
        "",
        f"*Built {now.astimezone(SGT).strftime('%Y-%m-%d %H:%M SGT')} by `python -m backend.unstructured.run_log`.*",
        "",
        "**No customer data on this page.** It shows only counts, dates, versions, statuses, costs and problem codes.",
        "The files themselves and the raw logs stay in `output/unstructured/`, which git ignores, because the files",
        "hold customer names, phones and addresses.",
        "",
        "## 1. How each file was made",
        "",
        "| File | Command | Made from | What happens | Model / version | Last made | Result | Cost |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for name, command, source, what in HOW_MADE:
        model, when, result, cost = results[name]
        if not built(name.split(" ")[0]):
            when, result = "not built yet", "—"
        lines.append(f"| `{name}` | `{command}` | {source} | {what} | {model} | {when} | {result} | {cost} |")
    lines += [
        "",
        "Order to run them: `ingest` → `extract_images` (paid; reuses saved answers, so a rerun costs US$0) →",
        "`build_index` → `python -m backend.unstructured.evals` (checks the results).",
        "",
        "**The app reads four of these files.** Before it shows a delivery-photo or Resolution Guide answer, it",
        "checks the fingerprint of " + ", ".join(f"`{n}`" for n in APP_READS) + " (and of the client's Excel).",
        "",
        "## 2. Checks on the results",
        "",
        f"- **Emails:** {email_sum.get('files', 0)} read. Complaint types: {_counts(email_sum.get('category'))}.",
        f"- **Emails with an order number:** {email_sum.get('with_order_number', 0)} of {email_sum.get('files', 0)}."
        f" Company accounts: {email_sum.get('corporate', 0)}.",
        # Count first ("34 block numbers"), so the line never looks like an address ("block 34") to a masker.
        "- **Personal data found in emails (counts only):** " + (", ".join(
            f"{int(v)} {k} numbers" for k, v in sorted((email_sum.get("pii_detected") or {}).items())
            if isinstance(k, str) and _num(v) is not None) or "none") + ".",
        f"- **Resolution Guide:** {policy_sum.get('chunks', 0)} chunks.",
        f"- **Delivery photos:** key fields match the database {pod_sum.get('all_key_fields_match_sql', 0)} of "
        f"{pod_sum.get('images', 0)}.",
        f"- **Price list:** effective from {', '.join(card_sum.get('effective_from') or ['—'])}.",
    ]
    flags = pod_sum.get("flags") if isinstance(pod_sum.get("flags"), dict) else {}
    codes = _issue_codes(list(ingest.get("files") or []) + list(images.get("files") or []))
    if flags or codes:
        lines += ["", "**Warnings the code found** (for a person or the app to look at):", "",
                  "| Code | How many | What it means |", "|---|---|---|"]
        for code, count in sorted(flags.items()):
            if isinstance(code, str) and _num(count) is not None:
                lines.append(f"| `{code}` | {_plural(int(count), 'photo')} | {EXPLAIN.get(code, '—')} |")
        for code, count in sorted(codes.items()):
            lines.append(f"| `{code}` | {_plural(count, 'file')} | {EXPLAIN.get(code, '—')} |")

    lines += ["", "## 3. AI spend", "",
              "| Run (SGT) | Tool | Model | Paid calls | Saved answers reused | Tokens in | Tokens out | Cost (US$) |",
              "|---|---|---|---:|---:|---:|---:|---:|"]
    total = 0.0
    for row in spend:
        cost = _num(row.get("est_cost_usd"))
        total += cost or 0
        lines.append("| {} | `{}` | `{}` | {} | {} | {} | {} | {} |".format(
            _sgt(row.get("run_at")), row.get("tool", "—"), row.get("model", "—"),
            int(_num(row.get("paid_calls")) or 0), int(_num(row.get("cache_hits")) or 0),
            f"{int(_num(row.get('prompt_tokens')) or 0):,}", f"{int(_num(row.get('completion_tokens')) or 0):,}",
            f"{cost:.4f}" if cost is not None else "free (local)"))
    if not spend:
        lines.append("| — | — | — | 0 | 0 | 0 | 0 | 0 |")
    lines += ["", f"**Total: US${total:.4f} of the US${TEAM_BUDGET_USD:.0f} team budget "
                  f"({total / TEAM_BUDGET_USD * 100:.2f}%).** Shared record: `docs/04-Testing_Evals/api_spend.md`.",
              "`build_index` shows one \"paid call\" per run, but it uses the free local model, so it costs nothing."]

    lines += ["", "## 4. Tool activity (every search, lookup and photo read)", ""]
    tools: Dict[str, List[Dict[str, Any]]] = {}
    for row in telemetry:
        tool = row.get("tool")
        if isinstance(tool, str) and re.fullmatch(r"[a-z_]{2,40}", tool):
            tools.setdefault(tool, []).append(row)
    if tools:
        stamps = [_sgt(r.get("ts")) for r in telemetry if r.get("ts")]
        lines += [f"{len(telemetry)} log lines, {stamps[0]} to {stamps[-1]}.", "",
                  "| Tool | Calls | Result | Why it failed | Typical time (ms) | Tokens | Cost (US$) |",
                  "|---|---:|---|---|---:|---:|---:|"]
        failure_codes: Counter = Counter()
        for tool, rows in sorted(tools.items()):
            statuses = Counter(r.get("status") for r in rows if isinstance(r.get("status"), str))
            # Error codes only (e.g. HTTP_429); free-text error messages are never copied.
            errors = Counter(r.get("error") for r in rows if r.get("status") == "failed"
                             and isinstance(r.get("error"), str) and re.fullmatch(r"[A-Z][A-Z0-9_]{2,40}", r["error"]))
            failure_codes.update(errors)
            times = [_num(r.get("latency_ms")) for r in rows if _num(r.get("latency_ms")) is not None]
            tokens = sum((_num(r.get("prompt_tokens")) or 0) + (_num(r.get("completion_tokens")) or 0) for r in rows)
            cost = sum(_num(r.get("cost_usd")) or 0 for r in rows)
            why = ", ".join(f"`{c}` {n}" for c, n in sorted(errors.items())) or "—"
            lines.append(f"| `{tool}` | {len(rows)} | {_counts(dict(statuses))} | {why} | "
                         f"{int(statistics.median(times)) if times else '—'} | {int(tokens):,} | {cost:.4f} |")
        lines += ["", "Photo reads (`pod_extract`, `ratecard_extract`) include reruns that reused saved answers, "
                      "which take 0 ms and cost nothing."]
        for code in sorted(failure_codes):
            lines.append(f"- `{code}`: {EXPLAIN.get(code, 'see the local telemetry log')}.")
    else:
        lines.append("No tool activity logged yet.")

    lines += ["", "## 5. Where the raw logs are (local only, never on GitHub)", "",
              "| Log | What it records |", "|---|---|",
              "| `output/unstructured/manifest.json` | Each email and the Excel: fingerprint, parser, status |",
              "| `output/unstructured/image_manifest.json` | Each photo: status, warnings, where the result went |",
              "| `output/unstructured/spend_log.jsonl` | Each AI run: calls, tokens, cost |",
              "| `output/unstructured/telemetry.jsonl` | Each tool call: tool, status, time, tokens (no text) |",
              "", "To refresh this page after a new run: `python -m backend.unstructured.run_log`.", ""]
    return "\n".join(lines)


def leaks(page: str) -> List[str]:
    """Return any email addresses or phone-like numbers found in the page (should be none)."""
    return EMAIL_RE.findall(page) + PHONE_RE.findall(page)


def main(argv: Optional[List[str]] = None) -> int:
    """Command-line entry: build the page and write it, unless the leak check finds personal data."""
    parser = argparse.ArgumentParser(description="Write Developer A's run log with no customer data.")
    parser.add_argument("--out-dir", type=Path, default=Path("output") / "unstructured",
                        help="folder with A's local logs (default: output/unstructured)")
    parser.add_argument("--page", type=Path, default=DEFAULT_PAGE, help=f"page to write (default: {DEFAULT_PAGE})")
    args = parser.parse_args(argv)
    page = build(args.out_dir)
    found = leaks(page)
    if found:
        print(f"ERROR: page not written; {len(found)} email/phone-like values found.", file=sys.stderr)
        return 1
    args.page.parent.mkdir(parents=True, exist_ok=True)
    args.page.write_text(page, encoding="utf-8", newline="\n")
    print(f"Wrote {args.page} ({len(page.splitlines())} lines, no email/phone-like values).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
