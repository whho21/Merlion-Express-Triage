"""Verify client Q&A wording before citing a supported operational rule."""
import hashlib
from pathlib import Path
from backend.unstructured.xlsx import XlsxError, read_workbook

ROOT = Path(__file__).resolve().parents[2]
REF = 'docs/00-Biz_Requirements/client_qa_v03_draft1.xlsx'
ANSWERS = {
  15: "Refunds. We don't know what's inside a parcel. The customer has to show a receipt. The delivery fee they paid is the rate card price plus GST. A video counts as a photo.",
  17: "Approvals and business customers. Yes, flag any refund over $50 that I haven't approved. We don't mark business customers in the log, so you'll only know it's one when the customer quotes their business account number. Count \"three complaints in a month\" by calendar month.",
  18: 'Parcel still in transit after the promised date. Send it to my team to trace.',
  30: '"Delivered" but the customer says it never came, and no proof of delivery. Send it to my team to trace straight away.',
}


def citation(row):
    path = ROOT / REF
    try:
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        values = dict(read_workbook(path)['Client Q&A'])[row]
        if values[0] != f'Q{row - 1}' or values[4] != ANSWERS[row]:
            return None
        if hashlib.sha256(path.read_bytes()).hexdigest() != before:
            return None
    except (OSError, ValueError, KeyError, IndexError, XlsxError):
        return None
    return {'source_id': f'client:Q{row - 1}', 'type': 'document', 'ref': REF,
            'locator': f'sheet:Client Q&A|row:{row}', 'record_key': None,
            'label': f'Client Q{row - 1}'}
