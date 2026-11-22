// Remembers the last session ID in this browser so the UI can recover after a backend restart.
// Kept per data source so a demo session ID is never sent to the real API.
import { featureSource } from '../config.js';

const SESSION_KEY = `merlion-last-session-id:${featureSource('triage')}`;
const RECENT_KEY = `merlion-recent-sessions:${featureSource('triage')}`;
const RECENT_MAX = 5;
// Keep the session IDs where the sessions themselves live: demo sessions are held
// per tab (sessionStorage in the mock server), live sessions on the server, so the
// IDs follow the same scope and a new tab never offers a demo session it cannot open.
const store = () => (featureSource('triage') === 'demo' ? sessionStorage : localStorage);

export function rememberSession(id) {
  try {
    if (id) store().setItem(SESSION_KEY, id);
    else store().removeItem(SESSION_KEY);
  } catch {
    // storage unavailable — recovery will report nothing to recover
  }
}

// Recent-sessions list for the "Resume a recent session" menu: newest first, at
// most five. Each entry keeps only the session ID, order reference, status and
// time: no customer names or email text (client Q32, Q40b), so the list is safe
// to keep in this browser.
// Label for a session still waiting on a choice: every distinct order number,
// so a two-parcel email is not shown as if it were one order.
function candidateLabel(candidates) {
  const ids = [...new Set(candidates.map((c) => String(c.order_id)))];
  if (ids.length === 1) return `${ids[0]} (V1/V2?)`;
  const more = ids.length > 2 ? ` +${ids.length - 2}` : '';
  return `${ids.slice(0, 2).join(' / ')}${more} (${ids.length} orders?)`;
}

export function rememberRecent(result) {
  if (!result?.session_id) return;
  const order = result.order
    ? `${String(result.order.system_version).toUpperCase()}-${result.order.order_id}`
    : result.candidates?.length
      ? candidateLabel(result.candidates)
      : null;
  const entry = {
    id: result.session_id,
    order,
    status: result.referral ? 'referral' : result.recommendation ? 'recommendation' : result.status,
    at: new Date().toISOString(),
  };
  try {
    const rest = readRecentSessions().filter((e) => e.id !== entry.id);
    store().setItem(RECENT_KEY, JSON.stringify([entry, ...rest].slice(0, RECENT_MAX)));
  } catch {
    // storage unavailable: the menu simply stays empty
  }
}

export function readRecentSessions() {
  try {
    const list = JSON.parse(store().getItem(RECENT_KEY) ?? '[]');
    return Array.isArray(list) ? list.filter((e) => e && typeof e.id === 'string').slice(0, RECENT_MAX) : [];
  } catch {
    return [];
  }
}

export function readRememberedSession() {
  try {
    return store().getItem(SESSION_KEY);
  } catch {
    return null;
  }
}
