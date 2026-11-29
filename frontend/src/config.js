// Runtime configuration (Lesson 2.11 pattern: import.meta.env + VITE_ prefix).
// Only non-secret values belong here. The LLM key never reaches the browser.
//
// Per-feature data source (John's handoff 17 Nov, API catalog §7):
//   feature listed in VITE_API_FEATURES  -> call the real API (both profiles)
//   not listed + demo profile            -> synthetic fixture, labelled "Demo data"
//   not listed + live profile            -> no call, "Not connected"
// A failing real call never falls back to fixtures.

const env = import.meta.env ?? {};

// Empty base = same-origin relative calls (/api/...), e.g. through the Vite dev proxy.
export const API_BASE = String(env.VITE_API_BASE_URL ?? '').trim().replace(/\/$/, '');

function parseBool(raw, fallback) {
  const v = String(raw ?? '').trim().toLowerCase();
  if (v === 'true') return true;
  if (v === 'false') return false;
  if (v !== '') console.warn(`VITE_USE_MOCK="${raw}" is not true/false; using ${fallback}.`);
  return fallback;
}

// true = demo profile (fixtures allowed for unconfigured features); false = live profile.
export const USE_MOCK = parseBool(env.VITE_USE_MOCK, true);

export const FEATURES = ['triage', 'weekly'];

// Comma list of features whose backend endpoints are ready, e.g. "triage" or "triage,weekly".
// triage = POST /api/complaints, POST /api/sessions/{id}/messages, GET /api/sessions/{id}
// weekly = GET /api/weekly/weeks, GET /api/weekly
export const API_FEATURES = new Set(
  String(env.VITE_API_FEATURES ?? '')
    .split(',')
    .map((s) => s.trim().toLowerCase())
    .filter((s) => {
      if (!s) return false;
      if (FEATURES.includes(s)) return true;
      console.warn(`VITE_API_FEATURES: unknown feature "${s}" ignored.`);
      return false;
    }),
);

/** 'live' | 'demo' | 'off' for one feature. */
export function featureSource(feature) {
  if (API_FEATURES.has(feature)) return 'live';
  return USE_MOCK ? 'demo' : 'off';
}

export const PROFILE = USE_MOCK ? 'demo' : 'live';

export const REQUEST_TIMEOUT_MS = 45000;
