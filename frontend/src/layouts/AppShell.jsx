import { PROFILE, featureSource } from '../config.js';
import RecentCases from '../components/triage/RecentCases.jsx';
import styles from './AppShell.module.css';

const SOURCE_TEXT = { live: 'live API', demo: 'demo data (synthetic)', off: 'not connected' };

const NAV = [
  { path: '/triage', label: 'Complaint triage', icon: '✉' },
  { path: '/weekly', label: 'Weekly insights', icon: '▤' },
  { path: '/how-it-works', label: 'How it works', icon: 'ⓘ' },
];

export default function AppShell({ current, children }) {
  return (
    <div className={styles.shell}>
      <aside className={styles.sidebar}>
        <div className={styles.brand}>
          <span className={styles.logo} aria-hidden="true">
            ME
          </span>
          <div>
            <strong>Merlion Express</strong>
            <span>CS Triage Assistant</span>
          </div>
        </div>
        <nav aria-label="Main">
          <ul className={styles.nav}>
            {NAV.map((n) => (
              <li key={n.path}>
                <a href={`#${n.path}`} className={`${styles.navLink} ${current === n.path ? styles.active : ''}`} aria-current={current === n.path ? 'page' : undefined}>
                  <span aria-hidden="true" className={styles.navIcon}>
                    {n.icon}
                  </span>
                  {n.label}
                </a>
              </li>
            ))}
          </ul>
        </nav>
        {current === '/triage' && featureSource('triage') !== 'off' && <RecentCases />}
        <div className={styles.sideFoot}>
          <span className={`${styles.envBadge} ${PROFILE === 'demo' ? styles.envMock : styles.envLive}`}>
            {PROFILE === 'demo' ? 'DEMO profile' : 'LIVE profile'}
          </span>
          <span>Triage: {SOURCE_TEXT[featureSource('triage')]}</span>
          <span>Weekly: {SOURCE_TEXT[featureSource('weekly')]}</span>
          <span>Recommendation-only</span>
          <span>Team 2 · AIE1-FT capstone</span>
        </div>
      </aside>
      <main className={styles.main}>{children}</main>
    </div>
  );
}
