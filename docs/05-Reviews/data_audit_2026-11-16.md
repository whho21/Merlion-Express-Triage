# Data audit — released package

- **Checked:** 16 Nov 2026, SGT. **Updated:** 22 Nov 2026 (structured verification and cleaned-case reconciliation
  executed against native MySQL).
- **Status:** **Audit complete for Checkpoint 1.** Every supplied file was opened and its file, row or page count
  recorded. A's semantic audit is complete for every email, POD scan and the rate card (section A below), and B's
  structured audit is complete for the SQL dump, GPS sample and Case Log. Remaining unknowns are documented as data
  limitations or traps; they are not silently resolved.
- **Package root:** `data/team2_merlion_express_package/` (local, Git-ignored).
- **Owners:** 
  - A/Ralph (unstructured), 
  - B/Jenn Fang (structured); 
  - E/Wai Hong reconciles package/setup checks; 
  - C/John reviews cross-source assumptions.

## Method and limits

Read the package brief and both briefing PDF pages. Read the full SQL dump, all GPS JSONL lines and all 90 email text files. Opened all 81 JPEG files with Pillow integrity verification; visually inspected the rate card. Parsed the SQL CREATE/INSERT statements into an in-memory SQLite database for aggregate checks; no client records
were committed or written into a replacement dataset. On 22 Nov, B also reproduced the source and cleaned counts
against native MySQL and executed the focused reconciliation checks below. This remains a data audit, not a MySQL
performance test. Developers should still verify their own local setup using
[seeding instructions](../../database/createdb_seed_sql_data.md).

JPEG decoding is not a full visual/OCR audit of every POD (that audit was done separately by A: section A3). Email readability is not successful order resolution. Epoch conversion alone does not establish the business timezone or a correction. Retain these distinctions when reporting checkpoint completion.

## Inventory and observed counts

| Source relative to package root `{DATA_PACKAGE_PATH}` -| Observed | Check completed | Remaining |
|---|---:|---|---|
| `/sql/merlion_ops.sql` | 1 dump; 3 tables | Parsed; aggregate key/join/null checks below; native MySQL counts verified 22 Nov | Cleaning reconciliation verified; unresolved data limitations remain in the trap list |
| `logs/gps_pings_sample.jsonl` | 60,000 records | 0 JSON parse failures; common keys `driver`, `ts`, `lat`, `lon`, `speed_kmh` | Duplicate and conflicting records profiled; timestamp alignment remains unresolved and is retained as an explicit trap |
| `docs/complaint_emails/` | 90 text files | All readable, non-empty and contain a Date header | **Done**: 90/90 parsed; unresolved v1/v2 choices are preserved as ambiguity rather than forced |
| `images/proof_of_delivery/` | 80 JPEGs | All decode; filenames all identify v1; all filename order keys match orders | A: **done** (A3): every card read by eye and by the class vision model; key fields match SQL 80/80; conflicts recorded. Client confirms these 80 are all there is (Q04) |
| `images/rate_cards/` | 1 JPEG | Decodes; visually read effective date: 1 April 2026 | A: **done** (A4): 12/12 prices extracted and checked. Client: no earlier card; April card applies to all orders; upper band limit inclusive (Q06/Q07) |
| `tabular/` | 0 files in the zip; **1 workbook supplied separately** (16 Nov, 8:00 PM, with the client's Q01/Q02 reply) | `CS_case_log_Oct25-Jun26.xlsx` opened 17 Nov: tab **Case Log** 505 rows × 16 columns; tab **Resolution Guide** v2 (2 Mar 2026), 9 rules + 3 notes, parsed and cited by row | **Done**: duplicate, date, money, order, driver and zone findings recorded; unresolved values remain explicit |
| `CLIENT_BRIEF.md` | 1 file | Read; compared expected sources with package | Track clarifications rather than invent absent rules |
| `BRIEFING_team2_merlion_express.pdf` | 1 file, 2 pages | Text read | Its old checkpoint date is superseded by team instruction; preserve original |

There are 175 non-OS-metadata files. Ignore `.DS_Store` when reconciling business inputs. The client's workbook is
one more business file, supplied separately; it is kept in `tabular/` (Git-ignored: it holds customer names and phones).

## Structured-data sanity

| Check | Observed result | Interpretation/action |
|---|---|---|
| Drivers | 40 rows | Use `driver_id` / `driver_code`, not a person's name, for identity |
| Orders | 25,833 rows: v1 11,499; v2 14,334 | System-aware identity is essential |
| Deliveries | 24,802 rows | Keep order status separate from observed delivery evidence |
| Order dates | v1: 1 Oct 2025–31 Jan 2026; v2: 1 Feb–30 Jun 2026 | Migration boundary visible in supplied data |
| Cross-system order-number reuse | 11,499 IDs occur in both systems | Never join or resolve by `order_id` alone |
| Duplicate `(system_version, order_id)` | 0 | Candidate cleaned primary key; raw `orders` declares no primary key |
| Null cells in the three supplied tables | 0 SQL NULL values | Does not establish that strings or business values are valid |
| Postal codes | All 25,833 are six numeric characters | Brief's malformed-postal-code issue not reproduced by this check; semantic validity remains unverified |
| Delivery → order joins using both keys | 0 orphan references | Preserve the composite join in tools |
| Delivery → driver joins using ID | 0 orphan references | GPS uses driver codes; map through the driver table |
| Orders without a delivery row | 1,031 | Investigate status/coverage; do not label all as failed or corrupt |
| Multiple delivery rows per composite order key | 0 | Current export provides at most one event; cannot infer a complete attempt history |
| Duplicate driver-name groups | 6 | Driver names are not reliable unique identifiers |
| Delivery outcomes | 21,865 delivered; 2,177 failed atte mpts; 760 returned | Outcomes are not equivalent to complaint counts |
| Orders before supplied rate-card effective date | 17,195 | **Client answered (Q06, 16 Nov):** no earlier card exists; apply the April card to all orders, labelled "applied retrospectively, per client" |
| Explicit zone/service-tier columns | Not present in supplied SQL tables | Do not infer a business mapping without an agreed rule; Q04 |

## GPS and image coverage

- All 60,000 GPS records have valid latitude/longitude ranges and non-negative speeds. Their 40 distinct driver codes match the supplied driver codes. This is an integrity check, not proof of delivery/location relevance.
- Epoch timestamps span **30 Sep 2025 15:02:59 UTC–30 Jun 2026 06:56:48 UTC**. Confirm source semantics and align driver/time windows before applying any offset; Q06.
- POD filename keys match orders but all 80 are labelled v1. No v2-labelled PODs were found. Absence from this export is not proof that delivery did not occur. **Client answered (Q04, 16 Nov):** these 80 scans are all there is; for orders after 1 Feb the app says exactly "no POD on file".
- The rate card starts 1 April 2026 and says it supersedes previous cards. No prior card was found. **Client answered (Q06, 16 Nov):** no earlier card exists; apply the April card to all orders, labelled "applied retrospectively, per client".

## Audit sign-off and remaining evidence limitations

- [x] B reproduced native MySQL counts: 40 drivers, 25,833 orders and 24,802 deliveries.
- [x] A reviewed the visual and extraction results, validated OCR uncertainty and tested image-to-order links beyond
      filenames: card order ref, date/time, driver, postal code and block match SQL 80/80; rate card 12/12 prices;
      doubtful fields flagged for an eye check (16 Nov; A3, A4, `Ralph_2026-11-16-A-tools-evidence-limits.md`).
      B review is optional while A's evidence stays file-backed (database design, 16 Nov).
- [x] A recorded email ambiguity and cross-source coverage: 47 ambiguous, 21 only v1, 2 only v2, 12 impossible;
      1 of 82 complaint numbers has a POD scan; 73 of 79 senders appear in the Case Log with an Order Ref (A2, A5).
- [x] B profiled identity resolution: unresolved email/order choices remain explicit rather than being forced to v1 or v2.
- [x] B checked GPS duplicates and alignment. Four driver/timestamp groups contain 8 conflicting observations; a
      conditional +8-hour diagnostic increases proximity matches but does not establish the correct clock offset.
- [x] B checked postal structure. All 25,833 values are six numeric characters; semantic validity cannot be confirmed
      from the supplied package because no authoritative postal/address validation source is present.
- [x] A audited the Resolution Guide when supplied: tab of the client workbook, v2 dated 2 Mar 2026, 9 rules + 3
      notes, each parsed and cited by sheet and row; the client's rate rules (Q03, Q06, Q07, Q08) applied in A's rate
      lookup (17 Nov, PR #11, `Ralph_2026-11-17-guide-and-client-answers.md`).
- [x] B audited the Case Log tab (505 rows × 16 columns): 3 exact duplicate groups produce 5 extra copies; date,
      category, contact, order and driver uncertainty is documented in the trap list.
- [x] B reconciled raw, canonical and membership counts against native MySQL: 505 raw rows, 500 canonical cases and
      505 memberships, with 0 unmapped rows and 5 merged duplicate memberships.
- [ ] C/E turn confirmed traps into checkable evals; owners verify expected answers.

### B — Executed structured verification (22 Nov 2026)

Native MySQL health and reconciliation checks were executed with
`database/check_clean_data.py` and `database/check_clean_cases.py`.
The 37 focused loader, date, money, identity and zone unit tests passed.

| Check | Executed result |
|---|---:|
| `drivers` / `orders` / `deliveries` | 40 / 25,833 / 24,802 |
| `raw_case_log` / `clean_cases` / `clean_case_members` | 505 / 500 / 505 |
| Unmapped raw rows / merged duplicate memberships | 0 / 5 |
| Cases with unresolved opened dates | 0 |
| Cases with unresolved order identity / driver / reporting zone | 75 / 38 / 5 |
| Weekly complaint Unknown-driver share | 38 / 500 (8%) |

The raw workbook was reprocessed into `raw_case_log` without increasing its
row count. The case transformation reconciled all 505 source rows to 500
canonical cases under `client-dedup-v1`. This is count-level idempotency for
the current source; it does not prove immutability across revised business
rules (T-B11).

See [package reconciliation](package_reconciliation_2026-11-16.md), [trap list](trap_list_2026-11-16.md) and
[client Q&A](../00-Biz_Requirements/client_qa_v02.xlsx). **Client questions were sent by John on 16 Nov, 6:42 PM and
answered by the client the same evening, 8:00 PM (Q01–Q08).** Each reply is logged in the client Q&A sheet.

## Detailed unstructured-source audit

Sections: **A — Unstructured sources** (below) · structured-source sanity checks and executed B verification above.
Package unzipped from `team2_merlion_express_package.zip` (NTULearn, 16 Nov 2026). No client records are copied
here: evidence cites file names, order numbers and driver codes only. Names, phone numbers, email addresses and
street addresses stay in `data/` (git-ignored).

---

## A — Unstructured sources (Developer A)

**Audited:** 16 Nov 2026 by Ralph (Developer A).
**Method:** every file was opened. The 80 POD scans and the rate card were read visually, one by one. Emails were
parsed by script (headers, order numbers, templates). Every extracted value was then cross-checked against
`sql/merlion_ops.sql`, which was parsed read-only and not loaded into MySQL.

### A1. Inventory and counts

| Source | Brief says | Received | Opened | Parse / read status |
|---|---|---:|---:|---|
| `docs/complaint_emails/*.txt` | 90 emails | **90** | 90 | All UTF-8, 248–312 bytes. All 4 headers (`From`, `To`, `Date`, `Subject`) present and parseable in every file |
| `images/proof_of_delivery/*.jpg` | 80 scans | **80** | 80 | All 80 readable by eye. No field unreadable. JPG, 30–60 KB |
| `images/rate_cards/*.jpg` | "rate cards" (no count) | **1** | 1 | `rate_card_apr2026.jpg`, readable |
| Resolution Guide (policy) | inside `tabular/` | **1** (sent separately) | 1 | Not in the zip. Arrived 16 Nov, 8:00 PM as tab "Resolution Guide" of `CS_case_log_Oct25-Jun26.xlsx` (client Q01/Q02): v2, 2 Mar 2026, 9 rules + 3 notes, all parsed; each cited by sheet and row |
| Case Log (same workbook) | inside `tabular/` | **1** tab (sent separately) | 1 | 505 rows × 16 columns; holds customer names and phones. Opened and counted by A on 17 Nov; content audit is B's |
| `BRIEFING_team2_merlion_express.pdf` (zip root) | not in manifest | 1 | 1 | 2 pages. Byte-identical to `docs/00-Biz_Requirements/` copy |
| `CLIENT_BRIEF.md` (zip root) | not in manifest | 1 | 1 | Identical to `docs/00-Biz_Requirements/CLIENT_BRIEF.md` |

### A2. Complaint emails (90)

| Check | Result |
|---|---|
| Date range | 2026-03-02 → 2026-06-30. All `+0800`. File-name date equals the `Date:` header in 90/90 |
| Per month | Mar 20 · Apr 18 · May 24 · Jun 28 |
| Recipient | All to the support address |
| Senders | 79 distinct; 10 senders wrote more than once (max 3). Personal free-mail addresses (PII) |
| Templates | **7 subjects only**: Wrong address delivered 17 · Item missing from parcel 16 · Where is my parcel?! 16 · COD amount wrong 14 · Late again — third time 11 · **Compliment for driver 8** · Parcel thrown over gate 8 |
| Order numbers | 82 emails have exactly one 5-digit number. 8 have none (all 8 are compliments, which name a driver code instead). **No email says V1 or V2** |
| Number → system (date-plausible) | **47 ambiguous** (exists in v1 and v2, both dated before the email) · 21 only v1 plausible · 2 only v2 · **12 impossible** (only a v2 order exists and it is dated after the email) |
| Corporate | 11 emails (all "Late again") cite account `MERL-C-0042` and say "Orders N and others" (only one order listed) |
| PII in body | 16 contain a phone number · 17 contain block numbers · all senders' addresses are name-based |

### A3. POD scans (80)

| Check | Result |
|---|---|
| System | **All 80 are v1** (`POD_v1_<order>.jpg`). **0 POD scans for v2 orders.** Client (Q04): these 80 are all there is; for orders after 1 Feb say exactly "no POD on file" |
| Card dates | 02/10/2025 → 01/12/2025 (order dates 2025-10-01 → 2025-11-28). **No overlap with the complaint period (Mar–Jun 2026)** |
| Order ref vs file name | 80/80 match |
| Card vs SQL (v1) | Order exists 80/80. **Date/time equals `deliveries.delivered_time` to the minute 80/80.** Driver equals driver code 80/80. Postal code equals `orders.postal_code` 80/80. Block equals SQL address block 80/80 |
| Date format | `DD/MM/YYYY HH:MM`, confirmed by the SQL match (e.g. `02/10/2025` = 2 Oct) |
| Scan quality | Most cards rotated ~1–3° with faint circular stains. **No stain hides a key value**; stains touch the signature on several cards. On `POD_v1_24377` the monospace "1" in the day looks like a letter "I" (OCR risk; SQL confirms 18/11) |
| Template variants | **26/80** have the footer "Thank you for shipping with Merlion Express!" instead of the hotline footer. At least 8 cards print one label or line in italic (`21604`, `22201`, `22220`, `24316`, `24410`, `24495`, `24876`, `25207`); on `24410` and `24876` it is the Date/Time line (values still match SQL) |
| Times | 2 outside 07:00–22:00: `20135` 22:51, `23025` 22:42 (both match SQL) |
| Received by | **27/80 give a role, not a name** ("mum", "neighbour", "front desk", "domestic helper"); several more are a single word. "Front desk" appears at HDB block addresses |
| Signature | Present on 80/80, including cards whose remark says the parcel was left outside |
| Remarks | 6 stock phrases + blank. **Card remark agrees with `deliveries.remarks` on only 7/80** (6 both blank, 1 both "neighbour") |
| COD | 9 cards say "COD collected $X". **SQL `cod_amount` is 0 for 8 of them**; `24002` card $121 vs SQL $211.86. 17 POD orders have SQL `cod_amount` > 0, and only 1 of those cards mentions COD |

### A4. Rate card (1)

| Check | Result |
|---|---|
| Validity | "STANDARD RATE CARD — EFFECTIVE 1 APRIL 2026 (supersedes all previous)". **No earlier card in the package.** v1 orders (Oct 2025–Jan 2026), v2 Feb–Mar 2026 and the 20 March complaints all predate it. **Client (Q06):** no earlier card exists; apply this card to all orders, labelled "applied retrospectively, per client" |
| Structure | 4 zones (Central · East/North-East · North/West · Sentosa/Jurong Island) × 3 weight bands (≤3 kg · 3–10 kg · 10–25 kg) + same-day surcharge column, plus a "CBD ERP hours (0730–1900)" surcharge row |
| Notes on card | COD handling 1.5% (min $2.00) · re-attempt $3.00 from 3rd attempt · no standard delivery on public holidays, express PH = 2× standard · rates before GST (9%) · corporate rebate 5% above 2,000 parcels/month · Sentosa same-day "not available" |
| Boundaries | **Bands overlap at 3 kg and 10 kg.** SQL has 13 orders at exactly 3.00 kg and 7 at exactly 10.00 kg. Max weight in SQL 24.0 kg (none above 25 kg). **Client (Q07):** the upper limit is inclusive: 3 kg → ≤3 band, 10 kg → 3–10, 25 kg → 10–25 |
| Inputs it needs | **Zone and service type (standard/same-day) are not columns in `orders`.** No postal-code → zone mapping in the package. **Client:** zone comes from the town in the delivery address, and the 5 ops zones group into the card's rate zones (Q03); every order is standard delivery (Q08) |
| Scan quality | Slight rotation, coffee-ring stains near values; every value legible |

### A5. Cross-source linkage (emails ↔ POD ↔ SQL)

- **Only 1 of 82 complaint order numbers has a POD scan in the package**: `22574` (`2026-06-19_014.txt`). That scan is
  the **v1** order delivered 29/10/2025, 235 days before the email; v2 `22574` was ordered 2026-02-27. The block the
  customer quotes from "the POD photo" matches neither the card nor SQL (v1 or v2).
- The 17 "Wrong address" emails all cite "the POD photo shows blk N". The package has a scan for only one of them,
  and in **17/17** neither quoted block matches the SQL address block for that number in either system.
- The 16 "Where is my parcel" emails say "ordered N days ago … still IN_TRANSIT". In **0/16** does SQL show an order
  with that number placed N days before the email and still in transit.
- `deliveries.remarks` and the POD card remarks use different vocabularies (SQL: handed to neighbour / gate locked /
  left at riser / called no answer).

### A6. What A will build from this (input to Stage 2)

- Emails: parse headers + body by code; classify by subject template; extract order number, driver code, corporate
  account, claimed amounts/blocks/days. **Done 16 Nov** (`backend/unstructured/`, 90/90 parsed ok; see
  `docs/03-Handoffs/Ralph_2026-11-16-email-parser.md`). Output is unmasked; **masking is B/C/D's job** (John,
  16 Nov) — phone numbers and sender addresses must be hidden before any LLM call or customer reply.
- POD: extract fields with the class vision endpoint, validate against SQL (all 80 should match). Record uncertainty
  and keep the image path as the citation. **Done 16 Nov: 80/80 match on every key field.**
- Rate card: extract once into a versioned table (`effective_from` 2026-04-01), with explicit band-boundary rules
  once the client answers. **Done: extracted 16 Nov (12/12 prices); client rules Q03/Q06/Q07/Q08 applied 17 Nov.**
- Policy search: ~~blocked until the Resolution Guide arrives~~ — **guide received 16 Nov** (client Q01/Q02) and
  parsed 17 Nov: 9 rules + 3 notes, each cited `sheet:Resolution Guide|row:<n>`.
- **Status 16 Nov:** POD + rate-card extraction, cache, SQL validation, `search_emails` / `search_policy` and 12
  eval cases are built (`backend/unstructured/`). **Image run done with the team key: 80/80 POD cards match SQL on
  every key field; rate card 12/12 prices; 12/12 evals pass; cost about US$0.32.** See
  `docs/03-Handoffs/Ralph_2026-11-16-A-tools-evidence-limits.md` and `docs/04-Testing_Evals/api_spend.md`.
- **Status 17 Nov:** client answers applied (guide, Q03/Q04/Q06/Q07/Q08); 18/18 A evals pass; no new spend. See
  `docs/03-Handoffs/Ralph_2026-11-17-guide-and-client-answers.md`.
- **Status 17 Nov (afternoon):** search is now keyword + FAISS vector index (team decision, 17 Nov meeting), 21/21
  A evals pass. See PR #13 and `docs/03-Handoffs/Ralph_2026-11-17-vector-index.md` (visible on `main` once #13 is
  merged).
