"""Write Developer A's run log as a Markdown page with NO customer data.  From the repo root:

    python -m backend.unstructured.run_log
    python -m backend.unstructured.run_log --out-dir output/unstructured --page docs/04-Testing_Evals/A_run_log.md

Reads the local logs in output/unstructured/ (git-ignored): manifest.json, image_manifest.json, spend_log.jsonl
and telemetry.jsonl. Copies ONLY allow-listed fields: counts, dates, versions, statuses, issue codes, tokens and
costs. It never copies email text, names, addresses, phone numbers, file fingerprints or record ids.
Every value it does copy is checked first: a word must be a label A's code itself writes (tool, model, version,
status, category, flag or code below), a date must be a real date and a count must be a number. Anything else is
shown as "other" / "unknown" / "—", never as the log's text, so a broken or tampered log cannot put a name on the
page and cannot stop the page being built. As a last guard the page is scanned for email addresses and phone-like
numbers and is not written if any are found.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, FrozenSet, List, Optional

from . import emails, llm, masking, pod, policy, ratecard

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
     "Hides names and addresses, then builds the search index. Default: the online model with the team key "
     "(only new or changed pieces are sent). With no key: a free local model."),
]

# Files the app's evidence cards fingerprint before they show a POD or Resolution Guide answer
# (backend/api_service/evidence.py).
APP_READS = ["pod_records.jsonl", "image_manifest.json", "policy_chunks.jsonl", "manifest.json"]

# The only words the page may copy from a log: the labels A's code writes. Taken from the code where it has a
# constant, so a version bump needs no change here. A label that is not listed is shown as "other".
# "answer" = the API's answer phrasing (backend/api_service/answer.py, 22 Nov) and "guardrail" = its intent gate
# (backend/api_service/gate.py); both write to the same spend log.
KNOWN_TOOLS = frozenset({"extract_images", "build_index", "pod_extract", "ratecard_extract", "embed_index",
                         "embed_query", "search_emails", "search_policy", "answer", "guardrail"})
KNOWN_MODELS = frozenset(llm.PRICES_USD_PER_MTOK) | {"local-tfidf-chargram-v1"}  # local_embed.MODEL_NAME (needs numpy)
KNOWN_VERSIONS = frozenset({emails.PARSER_VERSION, policy.PARSER_VERSION, pod.PROMPT_VERSION, ratecard.PROMPT_VERSION})
KNOWN_STATUSES = frozenset({"ok", "partial", "failed", "found", "not_found", "ambiguous"})
KNOWN_CATEGORIES = frozenset(emails.CATEGORIES)
KNOWN_PII = frozenset(name for name, _pattern, _mask in masking.MASK_RULES)
# Summary flags are the part before ":" (extract_images.py), e.g. "low_confidence:driver" -> "low_confidence".
KNOWN_FLAGS = frozenset({"cod_conflict_with_sql", "remark_contradicts_signature", "remark_contradicts_receiver",
                         "signature_absent_verify_by_eye", "order_ref_differs_from_file_name", "lookalike_repaired",
                         "low_confidence", "model_unreadable", "sql_mismatch", "file_name_not_POD_vN_order"})
KNOWN_CODES = frozenset({
    "MISSING_HEADER", "EMPTY_BODY", "NO_BODY", "BAD_HEADER_LINE", "DATE_NO_TIMEZONE", "BAD_DATE", "UNCLASSIFIED",
    "NO_ORDER_NUMBER", "MULTIPLE_ORDER_NUMBERS", "NOT_UTF8", "UNSUPPORTED_FORMAT", "BAD_XLSX", "EMPTY_SOURCE",
    "SOURCE_MISSING", "SURCHARGE_SIGN_MISSING", "PRICE_UNREADABLE", "NO_EFFECTIVE_DATE", "NO_RATES",
    "MODEL_UNREADABLE", "BAD_MODE", "INDEX_MISSING", "INDEX_CORRUPT", "INDEX_STALE", "INDEX_WRITE_FAILED", "NO_FAISS",
    "NO_EMBEDDER", "NETWORK", "NO_API_KEY", "BAD_RESPONSE"})
HTTP_CODE_RE = re.compile(r"HTTP_\d{3}")  # llm.py: HTTP_<status>
OTHER = "other"

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<![\d.])(?:\+?65[ -]?)?[689]\d{3}[ -]?\d{4}(?![\d.])")


def _load_json(path: Path) -> Optional[Dict[str, Any]]:
    """Read a JSON object from a file, or None if it is missing, unreadable or not an object."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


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


def _int(value: Any) -> str:
    """A count as text, or '—' if the log does not hold a number there."""
    number = _num(value)
    return str(int(number)) if number is not None else "—"


def _dict(value: Any) -> Dict[str, Any]:
    """value if it is a dict, else {} (a broken log must not stop the page)."""
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> List[Any]:
    """value if it is a list, else []."""
    return value if isinstance(value, list) else []


def _label(value: Any, known: FrozenSet[str]) -> str:
    """value if it is one of the labels A's code writes, '—' if missing, else 'other'. Log text is never copied
    as-is."""
    if value is None:
        return "—"
    return value if isinstance(value, str) and value in known else OTHER


def _code(value: Any) -> str:
    """An issue or error code A's code writes (incl. HTTP_<status>), else 'other'."""
    if isinstance(value, str) and (value in KNOWN_CODES or HTTP_CODE_RE.fullmatch(value)):
        return value
    return OTHER


def _date(value: Any) -> str:
    """A YYYY-MM-DD date, or 'unknown' if it is missing or not a real date (e.g. an undated price list)."""
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        try:
            return date.fromisoformat(value).isoformat()
        except ValueError:
            pass
    return "unknown"


def _counts(mapping: Any, known: FrozenSet[str]) -> str:
    """Format a {label: count} dict as 'late 3, ok 1' using only numeric counts. Labels A's code does not write
    are added up under 'other', so the totals stay right without copying the unknown text."""
    totals: Counter = Counter()
    for key, value in _dict(mapping).items():
        if _num(value) is not None:
            totals[_label(key, known)] += int(value)
    return ", ".join(f"{k} {n}" for k, n in sorted(totals.items())) or "—"


def _plural(count: int, word: str) -> str:
    """'1 photo', '2 photos'."""
    return f"{count} {word}" + ("" if count == 1 else "s")


def _issue_codes(files: List[Any]) -> Counter:
    """Count issue codes across manifest entries (codes only, never the messages)."""
    codes: Counter = Counter()
    for entry in files:
        for issue in _list(_dict(entry).get("issues")):
            if isinstance(issue, dict) and issue.get("code") is not None:
                codes[_code(issue.get("code"))] += 1
    return codes


def build(out_dir: Path, now: Optional[datetime] = None) -> str:
    """Build the run-log page from the local logs in out_dir and return it as Markdown."""
    now = now or datetime.now(SGT)
    ingest = _load_json(out_dir / "manifest.json") or {}
    images = _load_json(out_dir / "image_manifest.json") or {}
    spend = _load_jsonl(out_dir / "spend_log.jsonl")
    telemetry = _load_jsonl(out_dir / "telemetry.jsonl")

    # Every value below goes through _label / _code / _date / _int / _sgt / _num before it reaches the page.
    ingest_sum = _dict(ingest.get("summary"))
    email_sum = _dict(ingest_sum.get("emails"))
    policy_sum = _dict(ingest_sum.get("policy"))
    image_sum = _dict(images.get("summary"))
    pod_sum = _dict(image_sum.get("pod"))
    card_sum = _dict(image_sum.get("ratecard"))
    parsers = _dict(ingest.get("parsers"))
    prompts = _dict(images.get("prompts"))
    ingest_files = _list(ingest.get("files"))
    image_files = _list(images.get("files"))
    index_runs = [r for r in spend if r.get("tool") == "build_index"]
    index_cost = sum(_num(r.get("est_cost_usd")) or 0 for r in index_runs)
    image_runs = [r for r in spend if r.get("tool") == "extract_images"]
    paid_image_runs = [r for r in image_runs if (_num(r.get("paid_calls")) or 0) > 0]
    image_cost = sum(_num(r.get("est_cost_usd")) or 0 for r in image_runs)

    def built(path: str) -> bool:
        return (out_dir / path).exists()

    def version(mapping: Dict[str, Any], key: str) -> str:
        return _label(mapping.get(key), KNOWN_VERSIONS)

    ingest_when = _sgt(ingest.get("run_at"))
    images_when = _sgt(images.get("run_at"))
    first_paid = _sgt(paid_image_runs[0].get("run_at")) if paid_image_runs else "—"
    index_when = _sgt(index_runs[-1].get("run_at")) if index_runs else "—"
    index_model = _label(index_runs[-1].get("model"), KNOWN_MODELS) if index_runs else "—"
    image_model = _label(image_sum.get("model"), KNOWN_MODELS)
    emails_read = _int(email_sum.get("files"))
    pods_read = _int(pod_sum.get("images"))
    pods_match = _int(pod_sum.get("all_key_fields_match_sql"))
    chunks = _int(policy_sum.get("chunks"))

    results = {
        "emails.jsonl": (f"parser `{version(parsers, 'emails')}`", ingest_when,
                         f"{emails_read} emails: {_counts(email_sum.get('status'), KNOWN_STATUSES)}", "free"),
        "policy_chunks.jsonl": (f"parser `{version(parsers, 'policy')}`", ingest_when,
                                f"{chunks} chunks from {_int(policy_sum.get('files'))} file: "
                                f"{_counts(policy_sum.get('status'), KNOWN_STATUSES)}", "free"),
        "manifest.json": ("—", ingest_when, f"{len(ingest_files)} lines", "free"),
        "pod_records.jsonl": (f"`{image_model}`, prompt `{version(prompts, 'pod')}`",
                              f"first paid read {first_paid}; rebuilt from saved answers {images_when}",
                              f"{pods_read} photos: {_counts(pod_sum.get('status'), KNOWN_STATUSES)}; "
                              f"key fields match the database {pods_match} of {pods_read}",
                              f"US${image_cost:.4f} for all 81 photos"),
        "rate_cards.jsonl": (f"`{image_model}`, prompt `{version(prompts, 'ratecard')}`",
                             f"first paid read {first_paid}; rebuilt from saved answers {images_when}",
                             f"{_int(card_sum.get('images'))} photo: "
                             f"{_counts(card_sum.get('status'), KNOWN_STATUSES)}",
                             "included above"),
        "image_manifest.json": ("—", images_when, f"{len(image_files)} lines", "free"),
        "index/ (search index)": (f"`{index_model}`", index_when,
                                  f"rebuilt {len(index_runs)} times",
                                  f"US${index_cost:.4f} for all builds (local builds are free)" if index_cost else "free"),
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
    pii: Counter = Counter()
    for kind, count in _dict(email_sum.get("pii_detected")).items():
        if _num(count) is not None:
            pii[_label(kind, KNOWN_PII)] += int(count)
    flags: Counter = Counter()
    for flag, count in _dict(pod_sum.get("flags")).items():
        if _num(count) is not None:
            flags[_label(flag, KNOWN_FLAGS)] += int(count)
    # An undated price list has effective_from None: show "unknown" for it, not a crash (PR #43 review).
    price_dates = ", ".join(_date(d) for d in _list(card_sum.get("effective_from"))) or "—"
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
        f"- **Emails:** {emails_read} read. Complaint types: "
        f"{_counts(email_sum.get('category'), KNOWN_CATEGORIES)}.",
        f"- **Emails with an order number:** {_int(email_sum.get('with_order_number'))} of {emails_read}."
        f" Company accounts: {_int(email_sum.get('corporate'))}.",
        # Count first ("34 block numbers"), so the line never looks like an address ("block 34") to a masker.
        "- **Personal data found in emails (counts only):** "
        + (", ".join(f"{n} {kind} numbers" for kind, n in sorted(pii.items())) or "none") + ".",
        f"- **Resolution Guide:** {chunks} chunks.",
        f"- **Delivery photos:** key fields match the database {pods_match} of {pods_read}.",
        f"- **Price list:** effective from {price_dates}.",
    ]
    codes = _issue_codes(ingest_files + image_files)
    if flags or codes:
        lines += ["", "**Warnings the code found** (for a person or the app to look at):", "",
                  "| Code | How many | What it means |", "|---|---|---|"]
        for code, count in sorted(flags.items()):
            lines.append(f"| `{code}` | {_plural(count, 'photo')} | {EXPLAIN.get(code, '—')} |")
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
            _sgt(row.get("run_at")), _label(row.get("tool"), KNOWN_TOOLS), _label(row.get("model"), KNOWN_MODELS),
            int(_num(row.get("paid_calls")) or 0), int(_num(row.get("cache_hits")) or 0),
            f"{int(_num(row.get('prompt_tokens')) or 0):,}", f"{int(_num(row.get('completion_tokens')) or 0):,}",
            f"{cost:.4f}" if cost is not None else "free (local)"))
    if not spend:
        lines.append("| — | — | — | 0 | 0 | 0 | 0 | 0 |")
    lines += ["", f"**Total: US${total:.4f} of the US${TEAM_BUDGET_USD:.0f} team budget "
                  f"({total / TEAM_BUDGET_USD * 100:.2f}%).** Shared record: `docs/04-Testing_Evals/api_spend.md`.",
              "`build_index` with the local model shows one \"paid call\" per run but costs nothing; `embed_query` rows "
              "are search queries sent to the paid model (from `ask`, the evals or the search tools), a few tokens each.",
              "This table reads only this laptop's own spend log. Build this page on the laptop that made the paid "
              "photo reads (Developer A's), or the total will show too low."]

    lines += ["", "## 4. Tool activity (every search, lookup and photo read)", ""]
    tools: Dict[str, List[Dict[str, Any]]] = {}
    for row in telemetry:
        tools.setdefault(_label(row.get("tool"), KNOWN_TOOLS), []).append(row)
    if tools:
        stamps = [s for s in (_sgt(r.get("ts")) for r in telemetry) if s != "—"]
        span = f", {stamps[0]} to {stamps[-1]}" if stamps else ""
        lines += [f"{len(telemetry)} log lines{span}.", "",
                  "| Tool | Calls | Result | Why it failed | Typical time (ms) | Tokens | Cost (US$) |",
                  "|---|---:|---|---|---:|---:|---:|"]
        failure_codes: Counter = Counter()
        for tool, rows in sorted(tools.items()):
            statuses = Counter(r.get("status") for r in rows if isinstance(r.get("status"), str))
            # Known error codes only (e.g. HTTP_429); free-text error messages are counted as "other", never copied.
            errors = Counter(_code(r.get("error")) for r in rows
                             if r.get("status") == "failed" and r.get("error") is not None)
            failure_codes.update(errors)
            times = [_num(r.get("latency_ms")) for r in rows if _num(r.get("latency_ms")) is not None]
            tokens = sum((_num(r.get("prompt_tokens")) or 0) + (_num(r.get("completion_tokens")) or 0) for r in rows)
            cost = sum(_num(r.get("cost_usd")) or 0 for r in rows)
            why = ", ".join(f"`{c}` {n}" for c, n in sorted(errors.items())) or "—"
            lines.append(f"| `{tool}` | {len(rows)} | {_counts(dict(statuses), KNOWN_STATUSES)} | {why} | "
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
