import { useState } from 'react';
import { useTriage } from '../../contexts/triageContextObject.js';
import { readRecentSessions } from '../../utils/session.js';
import styles from '../../layouts/AppShell.module.css';

// Plain-language status for the Recent cases list (icon + words, never colour alone).
const STATUS = {
  found: { text: 'Answered', icon: '✓' },
  partial: { text: 'Partly answered', icon: '!' },
  ambiguous: { text: 'Needs confirmation', icon: '?' },
  not_found: { text: 'Not on file', icon: '∅' },
  refused: { text: 'Refused', icon: '⛔' },
  failed: { text: 'Failed', icon: '✕' },
  referral: { text: 'Referral', icon: '↗' },
  recommendation: { text: 'Recommendation', icon: '✓' },
};

const whenText = (iso) => {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const time = d.toLocaleTimeString('en-SG', { hour: '2-digit', minute: '2-digit' });
  return d.toDateString() === new Date().toDateString() ? time : `${d.toLocaleDateString('en-SG', { day: 'numeric', month: 'short' })} ${time}`;
};

// Open on wide screens; folded on phones so the list never pushes the case off screen.
const startOpen = () => (typeof window === 'undefined' || !window.matchMedia ? true : window.matchMedia('(min-width: 861px)').matches);

/**
 * Recent cases in this browser (up to five): order reference, status and time only,
 * no customer names or email text (client Q32, Q40b). One click reopens a case in
 * the same workspace; the active case is marked.
 */
export default function RecentCases() {
  const { state, actions } = useTriage();
  const [open] = useState(startOpen);
  const recent = readRecentSessions();
  const busy = state.phase === 'submitting';
  if (recent.length === 0) return null;

  return (
    <details className={styles.recent} open={open}>
      <summary className={styles.recentTitle}>Recent cases ({recent.length})</summary>
      <ul className={styles.recentList}>
        {recent.map((s) => {
          const st = STATUS[s.status] ?? { text: s.status, icon: '•' };
          const active = s.id === state.sessionId;
          return (
            <li key={s.id}>
              <button
                type="button"
                className={`${styles.recentItem} ${active ? styles.recentActive : ''}`}
                aria-current={active ? 'true' : undefined}
                onClick={() => actions.recover(s.id)}
                disabled={busy || active}
              >
                <span className={styles.recentOrder}>{s.order ?? 'No order yet'}</span>
                <span className={styles.recentMeta}>
                  <span className={styles.recentBadge}>
                    <span aria-hidden="true">{st.icon}</span> {st.text}
                  </span>
                  <span>{whenText(s.at)}</span>
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </details>
  );
}
