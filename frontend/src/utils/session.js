// Remembers the last session ID in this browser so the UI can recover after a backend restart.
// Kept per data source so a demo session ID is never sent to the real API.
import { featureSource } from '../config.js';

const SESSION_KEY = `merlion-last-session-id:${featureSource('triage')}`;
const RECENT_KEY = `merlion-recent-sessions:${featureSource('triage')}`;
const RECENT_MAX = 5;

export function rememberSession(id) {
  try {
    if (id) localStorage.setItem(SESSION_KEY, id);
    else localStorage.removeItem(SESSION_KEY);
  } catch {
    // storage unavailable — recovery will report nothing to recover
  }
}

// Recent-sessions list for the "Resume a recent session" menu: newest first, at
// most five. Each entry keeps only the session ID, order reference, status and
// time: no customer names or email text (client Q32, Q40b), so the list is safe
// to keep in this browser.
export function rememberRecent(result) {
  if (!result?.session_id) return;
  const order = result.order
    ? `${String(result.order.system_version).toUpperCase()}-${result.order.order_id}`
    : result.candidates?.length
      ? `${result.candidates[0].order_id} (V1/V2?)`
      : null;
  const entry = {
    id: result.session_id,
    order,
    status: result.referral ? 'referral' : result.recommendation ? 'recommendation' : result.status,
    at: new Date().toISOString(),
  };
  try {
    const rest = readRecentSessions().filter((e) => e.id !== entry.id);
    localStorage.setItem(RECENT_KEY, JSON.stringify([entry, ...rest].slice(0, RECENT_MAX)));
  } catch {
    // storage unavailable: the menu simply stays empty
  }
}

export function readRecentSessions() {
  try {
    const list = JSON.parse(localStorage.getItem(RECENT_KEY) ?? '[]');
    return Array.isArray(list) ? list.filter((e) => e && typeof e.id === 'string').slice(0, RECENT_MAX) : [];
  } catch {
    return [];
  }
}

export function readRememberedSession() {
  try {
    return localStorage.getItem(SESSION_KEY);
  } catch {
    return null;
  }
}
