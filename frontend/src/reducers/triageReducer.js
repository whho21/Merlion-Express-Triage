// Lesson 2.6 pattern: all triage state transitions in one reducer with explicit actions.

export const initialTriageState = {
  emailText: '',
  emailDate: '', // Issue #45: fallback cutoff when the pasted email has no Date: header
  phase: 'idle', // idle | submitting | done | error
  result: null,
  error: null,
  sessionId: null,
  history: [], // [{ role: 'user'|'assistant', text, at }]
  lastRequest: null, // { kind: 'submit'|'followUp'|'recover', payload } — used by Retry
  // Session opened from "Resume" or the Recent cases list. Its own email date is not
  // kept (client Q32), so a date typed for a new draft must not drive its hints.
  resumedSessionId: null,
};

export function triageReducer(state, action) {
  switch (action.type) {
    case 'setEmailText':
      return { ...state, emailText: action.text };

    case 'setEmailDate':
      return { ...state, emailDate: action.value };

    case 'requestStarted':
      // A new complaint starts a new conversation; follow-ups and retries keep it.
      return {
        ...state,
        phase: 'submitting',
        error: null,
        lastRequest: action.request,
        ...(action.request?.kind === 'submit' ? { result: null, sessionId: null, history: [], resumedSessionId: null } : {}),
      };

    case 'requestSucceeded': {
      const r = action.result;
      const assistantText =
        r.follow_up_answer ??
        r.recommendation?.summary ??
        r.referral?.summary ??
        r.clarification?.question ??
        r.abstention?.reason ??
        `Status: ${r.status}`;
      return {
        ...state,
        phase: 'done',
        result: r,
        sessionId: r.session_id ?? state.sessionId,
        history: [
          ...state.history,
          ...(action.userText ? [{ role: 'user', text: action.userText, at: Date.now() }] : []),
          { role: 'assistant', text: assistantText, at: Date.now() },
        ],
      };
    }

    case 'requestFailed':
      return {
        ...state,
        phase: 'error',
        error: action.error,
        ...(action.error?.code === 'SESSION_RESTART_REQUIRED' ? { result: null, sessionId: null, history: [] } : {}),
      };

    case 'recovered': {
      // The API does not return the pasted email (privacy), so the form stays empty.
      const saved = (action.result.messages ?? []).map((m, i) => ({ role: m.role, text: m.text, at: i }));
      return {
        ...state,
        phase: 'done',
        result: action.result,
        sessionId: action.result.session_id,
        emailText: '',
        resumedSessionId: action.result.session_id,
        history: [{ role: 'system', text: 'Session recovered after restart.', at: -1 }, ...saved],
      };
    }

    case 'reset':
      return { ...initialTriageState };

    default:
      throw new Error(`Unknown triage action: ${action.type}`);
  }
}
