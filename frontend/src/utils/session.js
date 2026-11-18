// Remembers the last session ID in this browser so the UI can recover after a backend restart.
// Kept per data source so a demo session ID is never sent to the real API.
import { featureSource } from '../config.js';

const SESSION_KEY = `merlion-last-session-id:${featureSource('triage')}`;

export function rememberSession(id) {
  try {
    if (id) localStorage.setItem(SESSION_KEY, id);
    else localStorage.removeItem(SESSION_KEY);
  } catch {
    // storage unavailable — recovery will report nothing to recover
  }
}

export function readRememberedSession() {
  try {
    return localStorage.getItem(SESSION_KEY);
  } catch {
    return null;
  }
}
