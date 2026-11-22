import { useEffect, useMemo, useState } from 'react';
import { getWeekly, getWeeks } from '../api/client.js';
import { featureSource } from '../config.js';
import SourceTag from '../components/SourceTag.jsx';
import NotConnected from '../components/NotConnected.jsx';
import ChartFrame from '../components/charts/ChartFrame.jsx';
import StackedColumns from '../components/charts/StackedColumns.jsx';
import BarList from '../components/charts/BarList.jsx';
import Heatmap from '../components/charts/Heatmap.jsx';
import Donut from '../components/charts/Donut.jsx';
import Sparkline from '../components/charts/Sparkline.jsx';
import { CitationList } from '../components/triage/Citations.jsx';
import styles from './Pages.module.css';

// Colour follows the entity (zone), never its rank. Unknown is hatched grey.
const ZONE_COLOR = {
  North: 'var(--series-1)',
  'North-East': 'var(--series-2)',
  East: 'var(--series-3)',
  Central: 'var(--series-4)',
  West: 'var(--series-5)',
  Unknown: 'var(--series-unknown)',
};
const RESOLUTION_COLOR = {
  Refund: 'var(--series-1)',
  'Re-deliver': 'var(--series-2)',
  Reject: 'var(--series-3)',
  'Apology only': 'var(--series-4)',
  Compensate: 'var(--series-5)',
};

const fmtWeek = (w) =>
  new Date(`${w}T00:00:00Z`).toLocaleDateString('en-SG', { day: 'numeric', month: 'short', timeZone: 'UTC' });
const fmtWeekLong = (w) =>
  new Date(`${w}T00:00:00Z`).toLocaleDateString('en-SG', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' });
// Unavailable calculations stay unknown ("—"), never zero (API catalog §3.4).
const isNum = (n) => typeof n === 'number' && Number.isFinite(n);
const num = (n) => (isNum(n) ? n : '—');
const sgd = (n) => (isNum(n) ? `S$${n.toLocaleString('en-SG', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : '—');
// Token counts read in millions once they pass seven figures (e.g. 2.09M tokens).
const fmtTokens = (n) => (isNum(n) ? (n >= 1_000_000 ? `${(n / 1_000_000).toFixed(2)}M` : n.toLocaleString('en-SG')) : '—');
// Spend keeps four decimals when the figure is real but tiny (complaint-flow usage).
const fmtUsd = (n) => (isNum(n) ? (n > 0 && n < 0.01 ? `$${n.toFixed(4)}` : `$${n.toFixed(2)}`) : '—');
const addOrNull = (a, b) => (isNum(a) && isNum(b) ? a + b : null);

const SOURCE = featureSource('weekly');

// Fill in missing lists/objects so the page never crashes; numeric totals keep their nulls.
function normalize(raw) {
  const r = raw ?? {};
  const zc = r.zone_category ?? {};
  return {
    ...r,
    period: r.period ?? {},
    totals: r.totals ?? {},
    definitions: Array.isArray(r.definitions) ? r.definitions : [],
    by_zone: Array.isArray(r.by_zone) ? r.by_zone : [],
    by_driver: Array.isArray(r.by_driver) ? r.by_driver : [],
    by_category: Array.isArray(r.by_category) ? r.by_category : [],
    by_resolution: Array.isArray(r.by_resolution) ? r.by_resolution : [],
    zone_category: {
      zones: Array.isArray(zc.zones) ? zc.zones : [],
      categories: Array.isArray(zc.categories) ? zc.categories : [],
      rows: Array.isArray(zc.rows) ? zc.rows : [],
    },
    trend: (Array.isArray(r.trend) ? r.trend : []).map((t) => ({ ...t, by_zone: t.by_zone ?? {} })),
    limitations: Array.isArray(r.limitations) ? r.limitations : [],
    citations: Array.isArray(r.citations) ? r.citations : [],
  };
}

// Weeks list, then the latest week. Pure async: callers decide what to set.
async function fetchInitial() {
  const res = await getWeeks();
  const list = Array.isArray(res?.weeks) ? res.weeks : [];
  if (!list.length) return { weeks: [], week: null, data: null };
  const latest = list[list.length - 1];
  return { weeks: list, week: latest, data: normalize(await getWeekly(latest)) };
}

export default function WeeklyPage() {
  const [weeks, setWeeks] = useState([]);
  const [week, setWeek] = useState(null);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(SOURCE !== 'off');
  // stage: 'initial' (weeks list -> latest week) or 'week' (one selected week)
  const [error, setError] = useState(null);
  const [zoneFilter, setZoneFilter] = useState(null);
  const [showUnknown, setShowUnknown] = useState(true);

  // Lesson 2.5: fetch on mount; loading starts true; state is only set after the await.
  useEffect(() => {
    if (SOURCE === 'off') return undefined;
    let ignore = false;
    (async () => {
      try {
        const r = await fetchInitial();
        if (ignore) return;
        setWeeks(r.weeks);
        setWeek(r.week);
        setData(r.data);
      } catch (err) {
        if (!ignore) setError({ err, stage: 'initial' });
      } finally {
        if (!ignore) setLoading(false);
      }
    })();
    return () => {
      ignore = true;
    };
  }, []);

  // Issue #3: if the weeks list failed, Retry repeats that whole first step (never week_start=null).
  async function retryInitial() {
    setLoading(true);
    setError(null);
    try {
      const r = await fetchInitial();
      setWeeks(r.weeks);
      setWeek(r.week);
      setData(r.data);
    } catch (err) {
      setError({ err, stage: 'initial' });
    } finally {
      setLoading(false);
    }
  }

  async function loadWeek(w) {
    if (!w) return;
    setWeek(w);
    setLoading(true);
    setError(null);
    try {
      setData(normalize(await getWeekly(w)));
    } catch (err) {
      setData(null); // never leave another week's numbers on screen under this week's label
      setError({ err, stage: 'week' });
    } finally {
      setLoading(false);
    }
  }

  const step = (delta) => {
    const i = weeks.indexOf(week) + delta;
    if (i >= 0 && i < weeks.length) loadWeek(weeks[i]);
  };

  // Derived values (Lesson 2.3: derive, don't store a second copy in state).
  const view = useMemo(() => (data ? deriveView(data, zoneFilter, showUnknown) : null), [data, zoneFilter, showUnknown]);

  return (
    <div className={styles.page}>
      <header className={styles.pageHeader}>
        <div>
          <h1 className={styles.h1}>
            Weekly complaints by driver &amp; zone <SourceTag source={SOURCE} />
          </h1>
          <p className={styles.lede}>Which drivers and zones cause the most complaints — with the counting rules on the page and unknowns kept visible.</p>
        </div>
      </header>

      {SOURCE === 'off' && <NotConnected feature="Weekly insights" />}

      {SOURCE !== 'off' && (
      <>
      <div className={`card ${styles.filterBar}`} role="group" aria-label="Filters">
        <div className={styles.weekPicker}>
          <button type="button" className="btn" onClick={() => step(-1)} disabled={loading || weeks.indexOf(week) <= 0} aria-label="Previous week">
            ‹
          </button>
          <label>
            <span className="visually-hidden">Week starting</span>
            <select value={week ?? ''} onChange={(e) => loadWeek(e.target.value)} disabled={!weeks.length}>
              {weeks.map((w) => (
                <option key={w} value={w}>
                  Week of {fmtWeekLong(w)}
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            className="btn"
            onClick={() => step(1)}
            disabled={loading || weeks.indexOf(week) >= weeks.length - 1}
            aria-label="Next week"
          >
            ›
          </button>
        </div>
        <div className={styles.filterChips} role="group" aria-label="Zone filter">
          <button type="button" className={`${styles.chip} ${!zoneFilter ? styles.chipOn : ''}`} aria-pressed={!zoneFilter} onClick={() => setZoneFilter(null)}>
            All zones
          </button>
          {Object.keys(ZONE_COLOR).map((z) => (
            <button
              key={z}
              type="button"
              className={`${styles.chip} ${zoneFilter === z ? styles.chipOn : ''}`}
              aria-pressed={zoneFilter === z}
              onClick={() => setZoneFilter(zoneFilter === z ? null : z)}
            >
              <span className={styles.dot} style={{ background: ZONE_COLOR[z] }} aria-hidden="true" />
              {z}
            </button>
          ))}
        </div>
        <label className={styles.toggle}>
          <input type="checkbox" checked={showUnknown} onChange={(e) => setShowUnknown(e.target.checked)} />
          Show unknown attribution
        </label>
      </div>

      {(SOURCE === 'demo' || data?.synthetic) && (
        <p className={styles.mockNote}>
          <strong>Synthetic data.</strong> Numbers are generated for the demo UI. Real figures will come from B’s <code>weekly_complaints</code> via C’s API.
        </p>
      )}

      {error && (
        <div className={styles.errorBox} role="alert">
          {error.stage === 'initial' ? 'Could not load the list of weeks: ' : `Could not load the week of ${fmtWeekLong(week)}: `}
          {error.err.message}{' '}
          {error.err.retryable !== false && (
            <button type="button" className="btn" onClick={() => (error.stage === 'initial' ? retryInitial() : loadWeek(week))}>
              Retry
            </button>
          )}
        </div>
      )}

      {!loading && !error && weeks.length === 0 && (
        <div className={`card ${styles.skeleton}`} role="status">
          <strong>No data found.</strong> The weekly service has no published weeks yet.
        </div>
      )}

      {loading && !data && <div className={`card ${styles.skeleton}`}>Loading weekly view…</div>}

      {view && (
        <div className={`${styles.weekly} ${loading ? styles.dim : ''}`} aria-busy={loading}>
          <section className={styles.kpis} aria-label="Key figures">
            <Kpi label="Complaints (all zones)" value={num(data.totals.complaints)} sub={`${data.period.week_start ?? '?'} → ${data.period.week_end ?? '?'} SGT`} spark={view.trendTotals} />
            <Kpi label="Duplicates merged" value={num(data.totals.duplicates_merged)} sub={`${num(data.totals.rows_logged)} rows logged → ${num(data.totals.complaints)} complaints`} />
            <Kpi label="Unknown zone / driver" value={`${num(data.totals.unknown_zone)} / ${num(data.totals.unknown_driver)}`} sub="kept visible, not dropped" tone="neutral" />
            <Kpi
              label="Refunds + vouchers"
              value={sgd(addOrNull(data.totals.refunds_sgd, data.totals.vouchers_sgd))}
              sub={`${sgd(data.totals.refunds_sgd)} refunds · ${sgd(data.totals.vouchers_sgd)} vouchers`}
            />
            <Kpi
              label="Guide vs agent gaps"
              value={num(data.totals.guide_gaps)}
              sub={
                isNum(data.totals.approvals_missing) && isNum(data.totals.approvals_needed)
                  ? `${data.totals.approvals_missing} of ${data.totals.approvals_needed} refunds > $50 lack approval`
                  : 'Approval check not available yet'
              }
              tone={
                !isNum(data.totals.guide_gaps)
                  ? 'neutral'
                  : data.totals.guide_gaps + (data.totals.approvals_missing ?? 0) > 0
                    ? 'warn'
                    : 'good'
              }
            />
            {/* Model token spend: A's file-backed spend log (api-catalog §6.1).
                The headline is the whole-log total — the seeded/paid runs sit in
                development weeks, which are outside the case-log timeline, so the
                selected complaint week is usually a real $0.00. The split shows the
                client requirement: total spend from batch ingestion AND the
                complaint flow. */}
            <Kpi
              label="Model spend (to date)"
              value={isNum(data.totals.model_spend_usd_total) ? `$${data.totals.model_spend_usd_total.toFixed(2)}` : '—'}
              sub={
                isNum(data.totals.model_spend_usd_total)
                  // Batch ingestion (extract_images/build_index) and complaint flow
                  // (answer phrasing, query embeddings) are totalled separately per
                  // client requirement; tiny-but-real flow costs keep four decimals.
                  ? `${fmtTokens(data.totals.model_tokens_total)} tokens · ${data.totals.model_calls_total.toLocaleString('en-SG')} calls · ingestion ${fmtUsd(data.totals.model_spend_batch_usd)} · complaint flow ${fmtUsd(data.totals.model_spend_flow_usd)}`
                  : 'spend log not published'
              }
              tone="neutral"
            />
          </section>

          <ChartFrame
            title="Complaints per week, by zone"
            subtitle={`12 weeks to ${fmtWeek(week)} · click a column to open that week`}
            legend={view.zoneSeries.map((s) => ({ label: s.label, color: s.color, hatched: s.hatched }))}
            table={{
              caption: 'Complaints per week by zone',
              columns: ['Week of', ...view.zoneSeries.map((s) => s.label), 'Total'],
              rows: data.trend.map((t) => [
                fmtWeekLong(t.week_start),
                ...view.zoneSeries.map((s) => t.by_zone?.[s.key] ?? 0),
                view.zoneSeries.reduce((sum, s) => sum + (t.by_zone?.[s.key] ?? 0), 0),
              ]),
            }}
          >
            {data.trend.length === 0 ? (
              <EmptyChart />
            ) : (
            <StackedColumns
              series={view.zoneSeries}
              columns={data.trend.map((t) => ({ key: t.week_start, label: t.week_start, values: t.by_zone }))}
              selectedKey={week}
              onSelect={loadWeek}
              formatLabel={fmtWeek}
              ariaLabel="Stacked column chart of weekly complaints by zone over the last 12 weeks"
            />
            )}
          </ChartFrame>

          <div className={styles.twoCol}>
            <ChartFrame
              title="Drivers with most complaints"
              subtitle={zoneFilter ? `Drivers whose main zone this week is ${zoneFilter}` : 'All zones · top 10 by complaints this week'}
              table={{
                caption: 'Complaints by driver',
                columns: ['Driver', 'Complaints', 'Main zone', 'Top category'],
                rows: view.drivers.map((d) => [d.driver_code, d.complaints, d.main_zone ?? '-', d.top_category ?? '-']),
              }}
            >
              {view.drivers.length === 0 && <EmptyChart />}
              <BarList
                maxItems={10}
                items={view.drivers.map((d) => ({
                  label: d.driver_code,
                  value: d.complaints,
                  sub: `${d.main_zone ?? '-'} · ${d.top_category ?? '-'}`,
                  unknown: d.driver_code === 'Unknown',
                }))}
              />
            </ChartFrame>

            <ChartFrame
              title="Complaints by zone"
              subtitle="Five ops zones from the delivery address (not rate-card bands) · click to filter"
              table={{
                caption: 'Complaints by zone',
                columns: ['Zone', 'Complaints'],
                rows: view.zones.map((z) => [z.zone, z.complaints]),
              }}
            >
              {view.zones.length === 0 && <EmptyChart />}
              <BarList
                items={view.zones.map((z) => ({ label: z.zone, value: z.complaints, color: ZONE_COLOR[z.zone], unknown: z.zone === 'Unknown' }))}
                onSelect={setZoneFilter}
                selected={zoneFilter}
              />
            </ChartFrame>
          </div>

          <div className={styles.twoCol}>
            <ChartFrame
              title="Zone × complaint type"
              subtitle="Where each kind of complaint concentrates"
              table={{
                caption: 'Complaints by zone and category',
                columns: ['Zone', ...data.zone_category.categories],
                rows: view.heatRows.map((r) => [r.zone, ...r.values]),
              }}
            >
              {view.heatRows.length === 0 ? (
                <EmptyChart />
              ) : (
                <Heatmap rows={view.heatRows} columns={data.zone_category.categories} ariaLabel="Heatmap of complaints by zone and category" />
              )}
            </ChartFrame>

            <ChartFrame
              title="How complaints were resolved"
              subtitle="Case-log resolution, checked against Resolution Guide v2"
              table={{
                caption: 'Resolution mix',
                columns: ['Resolution', 'Cases'],
                rows: data.by_resolution.map((r) => [r.resolution, r.cases]),
              }}
            >
              {data.by_resolution.length === 0 ? (
                <EmptyChart />
              ) : (
                <Donut
                  centerLabel="cases"
                  ariaLabel="Donut chart of resolutions"
                  slices={data.by_resolution.map((r) => ({ label: r.resolution, value: r.cases, color: RESOLUTION_COLOR[r.resolution] }))}
                />
              )}
            </ChartFrame>
          </div>

          <div className={styles.twoCol}>
            <section className={`card ${styles.defs}`} aria-label="Reporting definitions">
              <h3 className={styles.h3}>How these numbers are counted</h3>
              <dl>
                {data.definitions.map(([k, v]) => (
                  <div key={k} className={styles.defRow}>
                    <dt>{k}</dt>
                    <dd>{v}</dd>
                  </div>
                ))}
              </dl>
              <h3 className={styles.h3}>Limitations</h3>
              <ul className={styles.limitList}>
                {data.limitations.map((l) => (
                  <li key={l}>{l}</li>
                ))}
              </ul>
            </section>
            <section className={`card ${styles.defs}`} aria-label="Sources">
              <h3 className={styles.h3}>Sources</h3>
              <CitationList citations={data.citations} />
            </section>
          </div>
        </div>
      )}
      </>
      )}
    </div>
  );
}

function EmptyChart() {
  return <p className={styles.lede}>No data found for this view.</p>;
}

function Kpi({ label, value, sub, spark, tone }) {
  return (
    <div className={`card ${styles.kpi} ${tone ? styles[`kpi_${tone}`] : ''}`}>
      <span className={styles.kpiLabel}>
        {tone === 'warn' && <span aria-hidden="true">⚠ </span>}
        {label}
      </span>
      <div className={styles.kpiRow}>
        <span className={styles.kpiValue}>{value}</span>
        {spark && <Sparkline values={spark} />}
      </div>
      {sub && <span className={styles.kpiSub}>{sub}</span>}
    </div>
  );
}

function deriveView(data, zoneFilter, showUnknown) {
  const zoneKeys = Object.keys(ZONE_COLOR).filter((z) => (showUnknown ? true : z !== 'Unknown'));
  const visibleZones = zoneFilter ? [zoneFilter] : zoneKeys;
  const zoneSeries = visibleZones.map((z) => ({ key: z, label: z, color: ZONE_COLOR[z], hatched: z === 'Unknown' }));
  const drivers = data.by_driver
    .filter((d) => (zoneFilter ? d.main_zone === zoneFilter : true))
    .filter((d) => (showUnknown ? true : d.driver_code !== 'Unknown'));
  const zones = data.by_zone.filter((z) => (showUnknown ? true : z.zone !== 'Unknown')).sort((a, b) => b.complaints - a.complaints);
  const heatRows = data.zone_category.rows.filter((r) => (showUnknown ? true : r.zone !== 'Unknown')).filter((r) => (zoneFilter ? r.zone === zoneFilter : true));
  return {
    totals: data.totals,
    trendTotals: data.trend.map((t) => t.total).filter(isNum),
    zoneSeries,
    drivers,
    zones,
    heatRows,
  };
}
