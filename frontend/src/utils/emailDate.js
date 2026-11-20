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

// Local calendar date (YYYY-MM-DD) for the date input's max attribute.
export function todayLocal() {
  const now = new Date();
  const offset = now.getTimezoneOffset();
  return new Date(now.getTime() - offset * 60_000).toISOString().slice(0, 10);
}
