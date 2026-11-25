README - Developer A result files (Ralph, updated 20 Nov 2026)
=============================================================

WHAT THIS IS
The delivery-photo and rate-card results from A's code (made with paid AI on
16 Nov, US$0.32), plus the client's case-log Excel, which holds the
Resolution Guide.

PRIVATE
These files hold customer names, phones and addresses.
Keep them in this Drive folder only (team members). Never put them in Git or
Discord. Delete them after the demo on 27 Nov.

THE FILES
1. pod_records.jsonl     80 delivery photos, one record each: what the slip
                         says, how sure the AI was, and the check against the
                         database (key fields match 80 of 80).
2. rate_cards.jsonl      The April 2026 rate card as a price table
                         (12 prices, surcharges and notes).
3. image_manifest.json   One line per image: read OK or failed, and where the
                         result went.
4. CS_case_log_Oct25-Jun26.xlsx
                         The client's file (16 Nov email): "Case Log" 505 rows
                         + "Resolution Guide" 9 rules. Needed for the guide
                         search and the Resolution Guide card.

WHO USES THEM
- Jenn (B): your photo and price tools (get_pod, get_rate, your task 6) read
  these files through A's find_pod and lookup_rate.
- John (C): the app calls Jenn's tools and A's search tools.
- Jeffrey (D) and Wai Hong (E): the live app and the eval runner need all
  four files on your laptop.

HOW TO USE (everyone)
1. Put files 1-3 in your copy of the project:
       team2_merlion_express\output\unstructured\
   Put file 4 in:
       team2_merlion_express\data\tabular\
   Download it as it is. Do NOT open and save it in Excel first: the app
   checks the file's fingerprint and shows the guide card as "Failed" if
   even one byte changed.
2. Make the rest yourself. Free, no AI key needed. From the project folder:
       python -m backend.unstructured.ingest
       pip install -r backend/unstructured/requirements.txt
       python -m backend.unstructured.build_index
   ingest writes emails.jsonl, policy_chunks.jsonl and manifest.json. You
   need all three, plus the Excel, for the Resolution Guide card.
3. Check it works:
       python -m backend.unstructured.evals
   You should see: 21 pass, 0 fail.
4. Use the tools: search_policy, search_emails, find_pod, lookup_rate.
   Details: backend/unstructured/README.md on GitHub.

DO NOT RUN
       python -m backend.unstructured.extract_images
Without A's saved AI answers it calls the paid AI, which has no credit, and
it would overwrite these good files with failed ones. If you need it, ask
Ralph for the "cache" folder first.

Questions: Ralph (Developer A).
