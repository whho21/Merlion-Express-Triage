// Single place where the UI talks to the backend.
// Pages never call fetch() directly. Each feature chooses its own data source
// (see config.js): real API, synthetic fixture, or "not connected".
//
// Routes follow API catalog v0.9.1 §2 (agreed with C, 17 Nov).

import { API_BASE, REQUEST_TIMEOUT_MS, featureSource } from '../config.js';
import * as mock from './mockServer.js';
import { ApiError } from './errors.js';

export { ApiError };

export const ROUTES = {
  complaint: '/api/complaints', // POST { email_text }
  followUp: (sessionId) => `/api/sessions/${encodeURIComponent(sessionId)}/messages`, // POST { message? , selected_candidate? }
  session: (sessionId) => `/api/sessions/${encodeURIComponent(sessionId)}`, // GET -> saved result (restart recovery)
  weeks: '/api/weekly/weeks', // GET
  weekly: '/api/weekly', // GET ?week_start=YYYY-MM-DD
  health: '/api/health',
};

async function request(path, { method = 'GET', body } = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    const response = await fetch(`${API_BASE}${path}`, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });
    // Lesson 2.5: fetch does not throw on 4xx/5xx, so check response.ok ourselves.
    if (!response.ok) {
      let detail = null;
      try {
        detail = await response.json();
      } catch {
        // body was not JSON; keep the status only
      }
      throw new ApiError(detail?.error?.message ?? `Server error: ${response.status}`, {
        status: response.status,
        code: detail?.error?.code ?? 'HTTP_ERROR',
        retryable: detail?.error?.retryable ?? response.status >= 500,
      });
    }
    return await response.json();
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (err.name === 'AbortError') {
      throw new ApiError('The assistant took too long to answer.', { code: 'TIMEOUT' });
    }
    throw new ApiError('Cannot reach the triage service. Is the backend running?', { code: 'NETWORK' });
  } finally {
    clearTimeout(timer);
  }
}

// Issue #2: HTTP 200 with a body-level `status: failed` is an error, not a normal result.
function ensureNotFailed(result) {
  if (result?.status === 'failed') {
    throw new ApiError(result.error?.message ?? 'The complaint could not be processed.', {
      status: 200,
      code: result.error?.code ?? 'FAILED',
      retryable: result.error?.retryable === true,
    });
  }
  return result;
}

function notConnected(feature) {
  return new ApiError(`The ${feature} service is not connected in this live build.`, {
    code: 'NOT_CONNECTED',
    retryable: false,
  });
}

// Only the composite identity is sent; the API rejects extra candidate fields (422).
function identityOf(candidate) {
  return { system_version: candidate.system_version, order_id: Number(candidate.order_id) };
}

export async function submitComplaint({ emailText, emailDate, simulateFailure = false }) {
  const src = featureSource('triage');
  if (src === 'off') throw notConnected('triage');
  if (src === 'demo') return ensureNotFailed(await mock.submitComplaint({ emailText, simulateFailure }));
  // Issue #45: email_date is only sent when the pasted email carries no Date header.
  const body = { email_text: emailText };
  if (emailDate) body.email_date = emailDate;
  return ensureNotFailed(await request(ROUTES.complaint, { method: 'POST', body }));
}

export async function sendFollowUp({ sessionId, message, selectedCandidate }) {
  const src = featureSource('triage');
  if (src === 'off') throw notConnected('triage');
  const body = {};
  if (message) body.message = message;
  if (selectedCandidate) body.selected_candidate = identityOf(selectedCandidate);
  if (src === 'demo') return ensureNotFailed(await mock.sendFollowUp({ sessionId, ...body }));
  return ensureNotFailed(await request(ROUTES.followUp(sessionId), { method: 'POST', body }));
}

export async function getSession(sessionId) {
  const src = featureSource('triage');
  if (src === 'off') throw notConnected('triage');
  if (src === 'demo') return mock.getSession(sessionId);
  // A recovered `failed` result is still shown as the saved state, not retried.
  return request(ROUTES.session(sessionId));
}

export async function getWeeks() {
  const src = featureSource('weekly');
  if (src === 'off') throw notConnected('weekly');
  if (src === 'demo') return mock.getWeeks();
  return request(ROUTES.weeks);
}

export async function getWeekly(weekStart) {
  const src = featureSource('weekly');
  if (src === 'off') throw notConnected('weekly');
  if (src === 'demo') return mock.getWeekly(weekStart);
  return request(`${ROUTES.weekly}?week_start=${encodeURIComponent(weekStart)}`);
}
