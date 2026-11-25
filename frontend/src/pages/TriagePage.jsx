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
import StatusBanner from '../components/triage/StatusBanner.jsx';
import NotConnected from '../components/NotConnected.jsx';
import styles from './Pages.module.css';
import tStyles from '../components/triage/Triage.module.css';

// What the agent sees in the pending bubble while a follow-up runs.
function pendingText(request) {
  if (request?.kind !== 'followUp') return null;
  const { message, selectedCandidate: c } = request.payload ?? {};
  if (message) return message;
  if (c) return `It is the ${String(c.system_version).toUpperCase()} order ${c.order_id}.`;
  return 'Asking again…';
}

export default function TriagePage() {
  const { state, actions } = useTriage();
  const busy = state.phase === 'submitting';
  const kind = state.lastRequest?.kind;
  const source = featureSource('triage');
  // The Recent cases list lives in the sidebar; this button covers a remembered
  // session that is not in that list (e.g. saved by an older version).
  const canRecover = source !== 'off' && !state.result && !busy && Boolean(readRememberedSession()) && readRecentSessions().length === 0;

  // One workspace per case: once a case is open (or being triaged/opened), the
  // email form folds into the active-case bar, so a follow-up can never be typed
  // into the new-complaint box and start a duplicate ticket.
  const caseActive = Boolean(state.result) || busy;

  // Issue #60: true once the agent picks a candidate, so the result can offer
  // "Choose a different order". Cleared on every new submit or reset.
  const [pickedOrder, setPickedOrder] = useState(false);
  const hasHeader = hasEmailDateHeader(state.emailText);
  // A resumed session's own email date is not kept (client Q32), so the date typed
  // for a new draft must not drive its days-before and closest hints.
  const isResumed = Boolean(state.result?.recovered) || (Boolean(state.resumedSessionId) && state.result?.session_id === state.resumedSessionId);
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
    <div className={`${styles.page} ${styles.pageWide} ${state.result ? styles.pageFit : ''}`}>
      <header className={styles.pageHeader}>
        <div>
          <h1 className={styles.h1}>
            Complaint triage <SourceTag source={source} />
          </h1>
          {!caseActive && (
            <p className={styles.lede}>From one customer email to a cited, policy-based recommendation — or an honest “not on file”.</p>
          )}
        </div>
        {canRecover && (
          <div className={styles.headerActions}>
            <button type="button" className="btn" onClick={() => actions.recover()}>
              Resume last session
            </button>
          </div>
        )}
      </header>

      {source === 'off' ? (
        <NotConnected feature="Complaint triage" />
      ) : caseActive ? (
        <ActiveCaseBar result={state.result} busy={busy} kind={kind} emailText={state.emailText} onNew={reset} />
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

      {/* Follow-ups show their own loading line inside the case thread instead. */}
      {busy && kind !== 'followUp' && <ProgressSteps />}

      {state.phase === 'error' && (
        <ErrorPanel error={state.error} onRetry={() => actions.retry(state.lastRequest)} onReset={reset} />
      )}

      {/* Stays mounted during a follow-up, so the screen keeps its place. */}
      {state.result && (!busy || kind === 'followUp') && (
        <ResultView
          result={state.result}
          busy={busy}
          history={state.history}
          pending={busy ? pendingText(state.lastRequest) : null}
          onChooseCandidate={(c) => {
            setPickedOrder(true);
            actions.chooseCandidate(state.sessionId, c);
          }}
          emailDate={effectiveEmailDate}
          onChangeOrder={canChangeOrder ? changeOrder : undefined}
          onFollowUp={(msg) => actions.askFollowUp(state.sessionId, msg)}
        />
      )}
    </div>
  );
}

// Compact bar for the open case: status, order and session, the original email on
// demand, and the one clear way to start a new complaint.
function ActiveCaseBar({ result, busy, kind, emailText, onNew }) {
  return (
    <section className={`card ${tStyles.caseBar}`} aria-label="Active case">
      <div className={tStyles.caseBarStatus}>
        {result ? (
          <StatusBanner result={result} />
        ) : (
          <div className={`${tStyles.banner} ${tStyles.tone_info}`} role="status">
            <span className={tStyles.bannerIcon} aria-hidden="true">
              …
            </span>
            <strong>{kind === 'recover' ? 'Opening the saved case…' : 'Triaging the new complaint…'}</strong>
          </div>
        )}
      </div>
      <div className={tStyles.caseBarActions}>
        {emailText?.trim() && (
          <details className={tStyles.caseEmail}>
            <summary className="btn">Customer email</summary>
            <pre className={tStyles.caseEmailText}>{emailText}</pre>
          </details>
        )}
        <button type="button" className="btn btn-primary" onClick={onNew} disabled={busy}>
          New complaint
        </button>
      </div>
    </section>
  );
}
