import styles from './Triage.module.css';

const FRIENDLY = {
  NETWORK: 'The triage service is not reachable. Check that the backend is running, then retry.',
  TIMEOUT: 'The assistant took too long. Retrying usually works; if not, the LLM endpoint may be busy.',
  DEPENDENCY_UNAVAILABLE: 'Delivery records could not be checked. Nothing was guessed. Retry, or continue later.',
  DEPENDENCY_TIMEOUT: 'A data source took too long to answer. Nothing was guessed. Retry in a moment.',
  VALIDATION_ERROR: 'The request was not accepted. Check the email text (not blank, not too long) and try again.',
  SESSION_RESTART_REQUIRED: 'This older session cannot be safely verified. Start a new complaint.',
  SESSION_CONFLICT: 'This complaint changed while you were working on it. Retry, or start a new complaint.',
  SOURCE_CHANGED: 'The saved evidence can no longer be verified. Start a new complaint.',
  INTERNAL_ERROR: 'The service hit an unexpected problem. Nothing was saved incorrectly. Retry once.',
  NOT_CONNECTED: 'This feature is not connected in the live build.',
  SESSION_NOT_FOUND: 'That session is no longer available. Start a new triage.',
  NO_SESSION: 'There is no previous session saved in this browser.',
};

export default function ErrorPanel({ error, onRetry, onReset }) {
  const retryable = error?.retryable !== false;
  return (
    <div className={`${styles.banner} ${styles.tone_critical}`} role="alert">
      <span className={styles.bannerIcon} aria-hidden="true">
        ✕
      </span>
      <div className={styles.errorBody}>
        <strong>{FRIENDLY[error?.code] ?? (error?.status === 200 ? 'The complaint could not be processed.' : 'Something went wrong.')}</strong>
        <div className={styles.bannerMeta}>
          <span>{error?.message}</span>
          {error?.code && (
            <span>
              Code <code>{error.code}</code>
            </span>
          )}
        </div>
        <div className={styles.errorActions}>
          {retryable && (
            <button type="button" className="btn btn-primary" onClick={onRetry}>
              Retry
            </button>
          )}
          <button type="button" className="btn" onClick={onReset}>
            Start over
          </button>
        </div>
      </div>
    </div>
  );
}
