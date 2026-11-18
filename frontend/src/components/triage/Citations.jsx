import styles from './Triage.module.css';

const TYPE_LABEL = {
  sql: 'Table',
  tabular: 'Spreadsheet',
  image: 'Image',
  document: 'Email / document',
  log: 'GPS log',
};

/** Inline footnote marker, e.g. [3]. Links to the source list so keyboard and screen-reader users can follow it. */
export function CitationRefs({ ids }) {
  if (!ids?.length) return null;
  return (
    <span className={styles.refs}>
      {ids.map((n) => (
        <a key={n} href={`#cite-${n}`} className={styles.ref} aria-label={`Source ${n}`}>
          {n}
        </a>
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
export function CitationList({ citations }) {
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
          </div>
        </li>
      ))}
    </ol>
  );
}
