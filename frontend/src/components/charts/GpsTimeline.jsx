import styles from './Charts.module.css';

/**
 * Distance of the driver's GPS pings from a reference point over time, with the
 * recorded delivery time marked. Visualises the "GPS vs delivery time" check.
 * points: [{ t: 'HH:MM' (SGT), dist: metres, speed?: km/h }]
 * reference: 'position_at_delivery' (live: the driver's own GPS position at the
 *   recorded delivery time; there are no address coordinates; the card's note says
 *   so under the chart) or absent (demo: the address).
 * deliveredIndex: index of the first ping at or after delivery (from the API).
 */
export default function GpsTimeline({ points, deliveredAt, deliveredIndex, reference }) {
  if (!points?.length) return null;
  // Live: distances from the driver's own position at the recorded delivery time.
  const fromDriver = reference === 'position_at_delivery';
  const place = fromDriver ? "the driver's position at delivery time" : 'the address';
  const width = 440;
  const height = 120;
  const pad = { top: 10, right: 12, bottom: 22, left: 40 };
  const innerW = width - pad.left - pad.right;
  const innerH = height - pad.top - pad.bottom;
  const max = Math.max(200, ...points.map((p) => p.dist));
  const step = innerW / Math.max(1, points.length - 1);
  const x = (i) => (points.length === 1 ? pad.left + innerW / 2 : pad.left + i * step);
  const y = (d) => pad.top + (d / max) * innerH; // closer = higher
  const near = 200;
  const closest = points.reduce((best, p) => (p.dist < best.dist ? p : best), points[0]);

  // Delivery marker: halfway between the last ping before and the first after.
  const idx = Number.isInteger(deliveredIndex) ? deliveredIndex : points.findIndex((p) => p.t >= deliveredAt);
  let markX = null;
  if (deliveredAt && idx !== -1) {
    if (points.length === 1) markX = x(0);
    else if (idx <= 0) markX = pad.left;
    else if (idx >= points.length) markX = width - pad.right;
    else markX = x(idx) - step / 2;
  }
  const labelRight = markX !== null && markX > pad.left + innerW * 0.65;

  return (
    <figure style={{ margin: 0 }}>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className={styles.svg}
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
            strokeWidth="2"
            strokeLinejoin="round"
          />
        )}
        {points.map((p, i) => (
          <circle key={`${i}-${p.t}`} cx={x(i)} cy={y(p.dist)} r="4" fill="var(--series-1)" stroke="var(--surface-1)" strokeWidth="2">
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
          {points[0].t}
        </text>
        <text x={width - pad.right} y={height - 6} className={styles.axisText} textAnchor="end">
          {points[points.length - 1].t} SGT
        </text>
      </svg>
    </figure>
  );
}
