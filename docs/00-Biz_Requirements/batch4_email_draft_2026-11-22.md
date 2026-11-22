# Batch 4 client email draft — 22 Nov 2026 (SGT)

**To:** Priya Nair (Head of Customer Experience)
**Status:** Draft — not sent yet. The workbook (`client_qa_v04.xlsx`) lists Q41–Q43 as "Drafted"; fill in the actual "Date sent" when it goes out. Q42's date-sent cell currently shows 21 Nov by mistake.
**Batch:** 4 (Q41–Q43). These are the last rule clarifications before the assistant's build is frozen for the 26 Nov final sprint / 27 Nov demo.

---

**Subject:** Merlion Express triage assistant — 3 last rule confirmations (batch 4)

Dear Priya,

Thank you for the quick answers to the earlier batches — they're all built in. Three last
clarifications before we freeze the assistant's rules for your demo next Friday. As before,
a short reply to each is enough; anything we don't hear back on, we'll present as "referred
to your team to check" rather than guess.

**Q41 — Re-delivery and the re-attempt fee.** Your delivery export keeps one record per
order and overwrites it (your earlier answer), so we cannot see how many attempts a parcel
had. Your guide says "re-deliver; 3rd attempt onwards is chargeable per rate card ($3.00)".
When the assistant recommends a re-delivery for a failed delivery, is it right that we
(A) always present it as free, and your team confirms the $3.00 fee from your own records —
or would you prefer (B) something else?

**Q42 — Voucher and refund amounts within the guide caps.** The guide allows, for example,
a goodwill voucher up to $30 for damaged parcels, up to $20 for opened boxes, and for LOST
parcels a voucher up to $50 or a refund of declared value with proof of purchase. We don't
have item values or customer photos in our data (as per your earlier answers). Please
confirm: the assistant will recommend the outcome and the guide cap (e.g. "goodwill voucher
up to $20"), but never set the actual figure — your agent or CS team picks the amount within
the cap?

**Q43 — Assumed rule applications: please confirm each, or correct us.**

1. **Item missing, POD slip shows the box sealed:** the assistant rejects the claim and
   refers the customer to the merchant (guide rule).
2. **Item missing / damaged, no readable slip** (no POD on file for orders after 1 February,
   per your answer): the assistant refers these to your team to check, and your team requests
   any customer photos — that was our reading of your photo answer.
3. **Damaged parcel where the slip notes damage but no customer photo is on file:** the
   assistant applies the guide's no-photo branch (goodwill voucher up to $30).
4. **Tracking shows LOST:** the guide allows a voucher up to $50 or a refund of declared
   value with proof of purchase; since declared value and receipts are not in our data, the
   assistant will refer these to your team rather than propose an amount.

If you could reply by **Tuesday 24 November**, we can lock these rules in before our final
build on Thursday; otherwise we'll go with the "refer to your team" defaults above.

Many thanks,
John Phang
Team 2 — Merlion Express triage assistant (SCTP AI Engineering)
