import { useState } from 'react';
import { useTriage } from '../contexts/triageContextObject.js';
import { emailDateFromText, hasEmailDateHeader } from '../utils/emailDate.js';
import { readRecentSessions, readRememberedSession } from '../utils/session.js';
import { featureSource } from '../config.js';
import SourceTag from '../components/SourceTag.jsx';
import ComplaintForm from '../components/triage/ComplaintForm.jsx';
import ProgressSteps from '../components/triage/ProgressSteps.jsx';
import ErrorPanel from '../components/triage/ErrorPanel.jsx';
import ResultView from '../components/triage/ResultView.jsx';
import NotConnected from '../components/NotConnected.jsx';
import styles from './Pages.module.css';

// Plain-language status for the recent-sessions menu.
const STATUS_TEXT = {
  found: 'Answered',
  partial: 'Partly answered',
  ambiguous: 'Needs confirmation',
  not_found: 'Not on file',
  refused: 'Refused',
  failed: 'Failed',
  referral: 'Referral',
  recommendation: 'Recommendation',
};

const whenText = (iso) => {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const time = d.toLocaleTimeString('en-SG', { hour: '2-digit', minute: '2-digit' });
  return d.toDateString() === new Date().toDateString() ? time : `${d.toLocaleDateString('en-SG', { day: 'numeric', month: 'short' })} ${time}`;
};

export default function TriagePage() {
  const { state, actions } = useTriage();
  const busy = state.phase === 'submitting';
  const source = featureSource('triage');
  const canRecover = source !== 'off' && !state.result && Boolean(readRememberedSession());
  // Up to five recent sessions in this browser (order, status, time; no personal data).
  const recent = source !== 'off' && !state.result ? readRecentSessions() : [];

  // Issue #60: true once the agent picks a candidate, so the result can offer
  // "Choose a different order". Cleared on every new submit or reset.
  const [pickedOrder, setPickedOrder] = useState(false);
  // Session opened from "Resume": its own email date is not kept (client Q32), so the
  // date typed for a new draft must not drive its days-before and closest hints.
  const [resumedId, setResumedId] = useState(null);
  const hasHeader = hasEmailDateHeader(state.emailText);
  const isResumed = Boolean(state.result?.recovered) || (Boolean(resumedId) && state.result?.session_id === resumedId);
  const effectiveEmailDate = isResumed ? '' : hasHeader ? emailDateFromText(state.emailText) : state.emailDate;
  // Only offered while the email text is still on screen (not after a recovery).
  const canChangeOrder = pickedOrder && Boolean(state.result?.order) && Boolean(state.emailText?.trim());

  function submit(request) {
    setPickedOrder(false);
    actions.submit(request);
  }

  function reset() {
    setPickedOrder(false);
    actions.reset();
  }

  // Re-triage the same email and date as a new session; the candidate cards return.
  function changeOrder() {
    setPickedOrder(false);
    actions.submit({ emailText: state.emailText, emailDate: hasHeader ? undefined : state.emailDate });
  }

  return (
    <div className={styles.page}>
      <header className={styles.pageHeader}>
        <div>
          <h1 className={styles.h1}>
            Complaint triage <SourceTag source={source} />
          </h1>
          <p className={styles.lede}>From one customer email to a cited, policy-based recommendation — or an honest “not on file”.</p>
        </div>
        <div className={styles.headerActions}>
          {recent.length > 0 ? (
            <details style={{ position: 'relative' }}>
              <summary className="btn" style={{ listStyle: 'none', cursor: 'pointer' }}>
                Resume a recent session ▾
              </summary>
              <ul
                className="card"
                style={{ position: 'absolute', right: 0, zIndex: 10, minWidth: '18rem', margin: 'var(--space-2) 0 0', padding: 'var(--space-2)', listStyle: 'none' }}
              >
                {recent.map((s) => (
                  <li key={s.id}>
                    <button
                      type="button"
                      className="btn"
                      style={{ width: '100%', justifyContent: 'flex-start', marginBottom: 'var(--space-1)' }}
                      onClick={() => {
                        setResumedId(s.id);
                        actions.recover(s.id);
                      }}
                      disabled={busy}
                    >
                      {s.order ?? 'No order yet'} · {STATUS_TEXT[s.status] ?? s.status} · {whenText(s.at)}
                    </button>
                  </li>
                ))}
              </ul>
            </details>
          ) : (
            canRecover && (
              <button type="button" className="btn" onClick={() => {
                setResumedId(readRememberedSession());
                actions.recover();
              }} disabled={busy}>
                Resume last session
              </button>
            )
          )}
          {state.result && (
            <button type="button" className="btn" onClick={reset} disabled={busy}>
              New complaint
            </button>
          )}
        </div>
      </header>

      {source === 'off' ? (
        <NotConnected feature="Complaint triage" />
      ) : (
        <ComplaintForm
          value={state.emailText}
          emailDate={state.emailDate}
          onChange={actions.setEmailText}
          onEmailDateChange={actions.setEmailDate}
          onSubmit={submit}
          submitting={busy}
          isMock={source === 'demo'}
        />
      )}

      {busy && <ProgressSteps />}

      {state.phase === 'error' && (
        <ErrorPanel error={state.error} onRetry={() => actions.retry(state.lastRequest)} onReset={reset} />
      )}

      {state.result && state.phase !== 'submitting' && (
        <ResultView
          result={state.result}
          busy={busy}
          onChooseCandidate={(c) => {
            setPickedOrder(true);
            actions.chooseCandidate(state.sessionId, c);
          }}
          emailDate={effectiveEmailDate}
          onChangeOrder={canChangeOrder ? changeOrder : undefined}
          onFollowUp={(msg) => actions.askFollowUp(state.sessionId, msg)}
        />
      )}

      {state.history.length > 1 && (
        <details className={`card ${styles.history}`}>
          <summary>Session history ({state.history.length} messages)</summary>
          <ol>
            {state.history.map((m) => (
              <li key={m.at + m.role + m.text.slice(0, 10)}>
                <strong>{m.role}:</strong> {m.text}
              </li>
            ))}
          </ol>
        </details>
      )}
    </div>
  );
}
