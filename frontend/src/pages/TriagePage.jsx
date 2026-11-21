import { useState } from 'react';
import { useTriage } from '../contexts/triageContextObject.js';
import { emailDateFromText, hasEmailDateHeader } from '../utils/emailDate.js';
import { readRememberedSession } from '../utils/session.js';
import { featureSource } from '../config.js';
import SourceTag from '../components/SourceTag.jsx';
import ComplaintForm from '../components/triage/ComplaintForm.jsx';
import ProgressSteps from '../components/triage/ProgressSteps.jsx';
import ErrorPanel from '../components/triage/ErrorPanel.jsx';
import ResultView from '../components/triage/ResultView.jsx';
import NotConnected from '../components/NotConnected.jsx';
import styles from './Pages.module.css';

export default function TriagePage() {
  const { state, actions } = useTriage();
  const busy = state.phase === 'submitting';
  const source = featureSource('triage');
  const canRecover = source !== 'off' && !state.result && Boolean(readRememberedSession());

  // Issue #60: true once the agent picks a candidate, so the result can offer
  // "Choose a different order". Cleared on every new submit or reset.
  const [pickedOrder, setPickedOrder] = useState(false);
  const hasHeader = hasEmailDateHeader(state.emailText);
  const effectiveEmailDate = hasHeader ? emailDateFromText(state.emailText) : state.emailDate;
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
          {canRecover && (
            <button type="button" className="btn" onClick={actions.recover} disabled={busy}>
              Resume last session
            </button>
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
