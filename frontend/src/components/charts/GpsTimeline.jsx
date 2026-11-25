import styles from './Charts.module.css';

/**
 * Distance of the driver's GPS pings from a reference point over time, with the
 * recorded delivery time marked. Visualises the "GPS vs delivery time" check.
 * points: [{ t: 'HH:MM' (SGT), dist: metres, m?: minutes from delivery, speed?: km/h }]
 * reference: 'closest_ping' (live: distances from the closest recorded ping to the
 *   delivery time; the card's note explains it) or absent (demo: the address).
 * When every point has `m`, x is real time and the delivery line sits at m = 0
 * (#111 review); otherwise points are spaced evenly (demo data).
 */
export default function GpsTimeline({ points, deliveredAt, deliveredIndex, reference }) {
  if (!points?.length) return null;
  const place = reference === 'closest_ping' ? 'the closest recorded ping' : 'the address';
  const width = 720;
  const height = 200;
  const pad = { top: 14, right: 16, bottom: 26, left: 48 };
  const innerW = width - pad.left - pad.right;
  const innerH = height - pad.top - pad.bottom;
  const max = Math.max(200, ...points.map((p) => p.dist));
  const y = (d) => pad.top + (d / max) * innerH; // closer = higher
  const near = 200;
  const closest = points.reduce((best, p) => (p.dist < best.dist ? p : best), points[0]);

  const timed = points.every((p) => Number.isFinite(p.m));
  let x;
  let markX = null;
  if (timed) {
    // Real time: the axis spans the pings and the delivery moment (m = 0).
    const lo = Math.min(0, ...points.map((p) => p.m));
    const hi = Math.max(0, ...points.map((p) => p.m));
    const span = Math.max(1, hi - lo);
    const xm = (m) => pad.left + ((m - lo) / span) * innerW;
    x = (i) => xm(points[i].m);
    if (deliveredAt) markX = xm(0);
  } else {
    const step = innerW / Math.max(1, points.length - 1);
    x = (i) => (points.length === 1 ? pad.left + innerW / 2 : pad.left + i * step);
    const idx = Number.isInteger(deliveredIndex) ? deliveredIndex : points.findIndex((p) => p.t >= deliveredAt);
    if (deliveredAt && idx !== -1) {
      if (points.length === 1) markX = x(0);
      else if (idx <= 0) markX = pad.left;
      else if (idx >= points.length) markX = width - pad.right;
      else markX = x(idx) - step / 2;
    }
  }
  const labelRight = markX !== null && markX > pad.left + innerW * 0.65;
  const first = timed ? points.reduce((a, p) => (p.m < a.m ? p : a), points[0]) : points[0];
  const last = timed ? points.reduce((a, p) => (p.m > a.m ? p : a), points[0]) : points[points.length - 1];

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      className={styles.svg}
      style={{ maxHeight: 260 }}
      role="img"
      aria-label={`Driver distance from ${place} over time. Delivery recorded at ${deliveredAt} SGT. Closest ping ${closest.dist} metres at ${closest.t}.`}
    >
      <rect x={pad.left} y={pad.top} width={innerW} height={y(near) - pad.top} className={styles.nearBand} />
      <text x={pad.left + 4} y={pad.top + 11} className={styles.axisText}>
        within {near} m
      </text>
      <line x1={pad.left} x2={width - pad.right} y1={y(0)} y2={y(0)} className={styles.grid} />
      <text x={pad.left - 6} y={y(0)} className={styles.axisText} textAnchor="end" dominantBaseline="middle">
        0 m
      </text>
      <text x={pad.left - 6} y={y(max)} className={styles.axisText} textAnchor="end" dominantBaseline="middle">
        {max >= 1000 ? `${(max / 1000).toFixed(1)}k` : max} m
      </text>
      {points.length > 1 && (
        <polyline
          points={points.map((p, i) => `${x(i)},${y(p.dist)}`).join(' ')}
          fill="none"
          stroke="var(--series-1)"
          strokeWidth="2.5"
          strokeLinejoin="round"
        />
      )}
      {points.map((p, i) => (
        <circle key={`${i}-${p.t}`} cx={x(i)} cy={y(p.dist)} r="5" fill="var(--series-1)" stroke="var(--surface-1)" strokeWidth="2">
          <title>{`${p.t} SGT — ${p.dist} m from ${place}${p.speed != null ? `, ${p.speed} km/h` : ''}`}</title>
        </circle>
      ))}
      {markX !== null && (
        <g>
          <line x1={markX} x2={markX} y1={pad.top} y2={pad.top + innerH} className={styles.deliveredLine} />
          <text
            x={labelRight ? markX - 4 : markX + 4}
            y={pad.top + 11}
            textAnchor={labelRight ? 'end' : 'start'}
            className={styles.axisTextStrong}
          >
            delivered {deliveredAt}
          </text>
        </g>
      )}
      <text x={pad.left} y={height - 6} className={styles.axisText}>
        {timed && first.m > 0 ? deliveredAt : first.t}
      </text>
      <text x={width - pad.right} y={height - 6} className={styles.axisText} textAnchor="end">
        {timed && last.m < 0 ? deliveredAt : last.t} SGT
      </text>
    </svg>
  );
}
