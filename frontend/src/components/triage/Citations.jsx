import { API_BASE, featureSource } from '../../config.js';
import styles from './Triage.module.css';

// Issue #61 item 10: the API serves only images cited in this session
// (GET /api/images/{ref}?session_id=...). Each path segment is encoded so the
// slashes in the ref stay as path separators. API_BASE is '' in dev, so the
// request goes through the Vite /api proxy like every other call.
function imageUrl(ref, sessionId) {
  const path = String(ref).split('/').map(encodeURIComponent).join('/');
  return `${API_BASE}/api/images/${path}?session_id=${encodeURIComponent(sessionId)}`;
}

const TYPE_LABEL = {
  sql: 'Table',
  tabular: 'Spreadsheet',
  image: 'Image',
  document: 'Email / document',
  log: 'GPS log',
};

// A citation marker is an in-page action, not a link: a <button> has no URL, so
// middle-click or "Open link in new tab" can no longer open the invalid
// #cite-n route (Issue #60, P3 follow-up from the PR #36 review). These inline
// resets remove the browser's default button border and font so the marker
// keeps the existing .ref chip look.
const REF_RESET = { border: 0, font: 'inherit', lineHeight: 'inherit', cursor: 'pointer' };

/** Inline footnote marker, e.g. [3]. A button that scrolls to the source list, usable by keyboard and screen readers. */
export function CitationRefs({ ids }) {
  if (!ids?.length) return null;

  // Hash routing owns location.hash (#/triage). Following href="#cite-n" would
  // change the route and show "Page not found" (Issue #34), so scroll in code
  // instead and keep the route and the current result.
  function goToSource(event, n) {
    event.preventDefault();
    if (!document.getElementById(`cite-${n}`)) return;
    // The source list sits in the Sources tab of the case panel: show it, then
    // scroll to the source once the tab is visible.
    window.dispatchEvent(new Event('merlion:show-sources'));
    requestAnimationFrame(() =>
      requestAnimationFrame(() => {
        const target = document.getElementById(`cite-${n}`);
        if (!target) return;
        target.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        target.focus({ preventScroll: true });
      }),
    );
  }

  return (
    <span className={styles.refs}>
      {ids.map((n) => (
        <button
          key={n}
          type="button"
          onClick={(event) => goToSource(event, n)}
          className={styles.ref}
          style={REF_RESET}
          aria-label={`Source ${n}`}
        >
          {n}
        </button>
      ))}
    </span>
  );
}

/**
 * Source-specific record keys (API catalog §3.3): resolved orders use
 * {system_version, order_id}; unresolved email keys can hold order_numbers.
 * Anything else is shown as key=value, never as "undefined".
 */
function formatKey(key) {
  if (!key || typeof key !== 'object') return null;
  if (key.system_version && key.order_id != null) return `${String(key.system_version).toUpperCase()}-${key.order_id}`;
  if (Array.isArray(key.order_numbers)) {
    return key.order_numbers.length ? `order no. ${key.order_numbers.join(', ')} (system not confirmed)` : null;
  }
  const parts = Object.entries(key)
    .filter(([, v]) => v !== null && v !== undefined && v !== '')
    .map(([k, v]) => `${k}=${Array.isArray(v) ? v.join(',') : v}`);
  return parts.length ? parts.join(' · ') : null;
}

/** Numbered source list: every fact on screen traces back to a table, file or image. */
export function CitationList({ citations, sessionId }) {
  // Photos can only be opened from the live API (demo data has no image route).
  const canOpenImages = Boolean(sessionId) && featureSource('triage') !== 'demo';
  if (!citations?.length) {
    return <p className={styles.mutedText}>No sources were used for this answer.</p>;
  }
  return (
    <ol className={styles.citeList}>
      {citations.map((c) => (
        <li key={c.n} id={`cite-${c.n}`} className={styles.citeItem} tabIndex={-1}>
          <span className={styles.citeNum}>{c.n}</span>
          <div>
            <div className={styles.citeTitle}>
              {c.label ?? c.source_id}
              <span className={styles.typeChip}>{TYPE_LABEL[c.type] ?? c.type}</span>
            </div>
            <div className={styles.citeMeta}>
              <code>{c.ref}</code>
              {c.locator && (
                <>
                  {' · '}
                  <code>{c.locator}</code>
                </>
              )}
              {formatKey(c.record_key) && (
                <>
                  {' · '}
                  <code>{formatKey(c.record_key)}</code>
                </>
              )}
            </div>
            {/* A real URL, so opening it in a new tab is intended here. */}
            {c.type === 'image' && canOpenImages && (
              <a className={styles.citeMeta} href={imageUrl(c.ref, sessionId)} target="_blank" rel="noopener noreferrer">
                View photo ↗
              </a>
            )}
          </div>
        </li>
      ))}
    </ol>
  );
}
