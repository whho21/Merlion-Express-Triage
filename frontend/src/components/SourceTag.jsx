import styles from './SourceTag.module.css';

const LABEL = { live: 'Live', demo: 'Demo data', off: 'Not connected' };

/** Says where the data on this screen comes from (real API, synthetic fixture, or nothing). */
export default function SourceTag({ source }) {
  return (
    <span className={`${styles.tag} ${styles[source]}`} title={source === 'demo' ? 'Synthetic data for the demo, not client data' : undefined}>
      {LABEL[source] ?? source}
    </span>
  );
}
