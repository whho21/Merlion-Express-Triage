// Issue #45: the email's Date header is the trusted order-eligibility cutoff.
// A pasted body without headers carries no date, so the form asks for one.
// Only the leading header block is inspected, mirroring the backend parser.

export function hasEmailDateHeader(text) {
  if (!text) return false;
  const lines = text.replace(/^\uFEFF/, '').split(/\r?\n/);
  for (const line of lines) {
    if (!line.trim()) break; // header block ended
    if (/^date\s*:/i.test(line)) return true;
    if (!/^[ \t]/.test(line) && !/^[A-Za-z][A-Za-z-]*\s*:/.test(line)) break;
  }
  return false;
}

// Spell out a YYYY-MM-DD date, e.g. "Tue, 30 June 2026", so the agent can see
// at a glance which year the date picker holds (Issue #60: a wrong year hides
// every candidate). Returns '' for an empty or malformed value.
export function formatLongDate(iso) {
  const [y, m, d] = String(iso ?? '').split('-').map(Number);
  if (!y || !m || !d) return '';
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString('en-SG', {
    weekday: 'short',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    timeZone: 'UTC',
  });
}

const MONTHS = { jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6, jul: 7, aug: 8, sep: 9, oct: 10, nov: 11, dec: 12 };

// Calendar date (YYYY-MM-DD) from the email's Date: header, e.g.
// "Date: Mon, 02 Mar 2026 13:14:00 +0800" -> "2026-03-02". Uses the date as
// written in the header (the sender's local day). Returns '' if there is none.
export function emailDateFromText(text) {
  if (!text) return '';
  const lines = text.replace(/^\uFEFF/, '').split(/\r?\n/);
  for (const line of lines) {
    if (!line.trim()) break; // header block ended
    const m = /^date\s*:\s*(?:[A-Za-z]{3},?\s*)?(\d{1,2})\s+([A-Za-z]{3})[A-Za-z]*\s+(\d{4})/i.exec(line);
    if (m) {
      const month = MONTHS[m[2].toLowerCase()];
      return month ? `${m[3]}-${String(month).padStart(2, '0')}-${m[1].padStart(2, '0')}` : '';
    }
    if (!/^[ \t]/.test(line) && !/^[A-Za-z][A-Za-z-]*\s*:/.test(line)) break;
  }
  return '';
}

// Whole days from an order's created date to the email date (both YYYY-MM-DD).
// Positive = created before the email. Returns null if either date is missing.
// Issue #60: helps the agent see which candidate fits the complaint.
export function daysBefore(created, emailIso) {
  const a = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(created ?? ''));
  const b = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(emailIso ?? ''));
  if (!a || !b) return null;
  const toDay = (m) => Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  return Math.round((toDay(b) - toDay(a)) / 86_400_000);
}

// Local calendar date (YYYY-MM-DD) for the date input's max attribute.
export function todayLocal() {
  const now = new Date();
  const offset = now.getTimezoneOffset();
  return new Date(now.getTime() - offset * 60_000).toISOString().slice(0, 10);
}
