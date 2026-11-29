/** Live profile, feature endpoint not configured: no call is made and no fixture is shown. */
export default function NotConnected({ feature }) {
  return (
    <div className="card" style={{ padding: 'var(--space-6)', textAlign: 'center' }} role="status">
      <strong>{feature} is not connected</strong>
      <p style={{ margin: '6px 0 0', color: 'var(--text-secondary)', fontSize: 'var(--text-sm)' }}>
        This live build has no backend endpoint configured for this feature yet, so nothing is shown. No demo data is
        substituted.
      </p>
    </div>
  );
}
