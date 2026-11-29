import { useEffect, useRef, useState } from 'react';
import { CitationList, CitationRefs } from './Citations.jsx';
import GpsTimeline from '../charts/GpsTimeline.jsx';
import { daysBefore } from '../../utils/emailDate.js';
import styles from './Triage.module.css';

const EVIDENCE_ICON = { found: '✓', partial: '!', not_found: '∅', failed: '✕', ambiguous: '?' };
const EVIDENCE_TEXT = { found: 'Found', partial: 'Partial', not_found: 'Not on file', failed: 'Failed', ambiguous: 'Ambiguous' };
// Short labels for the one-line verification summary on the decision card.
const CHECK_LABEL = { delivery: 'Delivery', pod: 'POD', gps: 'GPS', rate: 'Rate card' };

// Both wordings of the "cannot answer" reply (PHRASES in backend answer.py), so the
// help line shows for either one. The why / next-step topics are only offered when
// the case has a decision to explain (John's #105 review, points 1 and 2).
const CANNOT_ANSWER = ['cannot be answered from the saved verified evidence', 'evidence is insufficient to answer this question'];
const isCannotAnswer = (text) => CANNOT_ANSWER.some((p) => String(text).includes(p));
const answerHelp = (hasDecision) =>
  `I can answer about: proof of delivery, GPS, rate card, delivery record, related emails${hasDecision ? ', or why / what to do next' : ''}.`;

/**
 * One case workspace that fits the window. Left: the decision, then the evidence as
 * one line each (most relevant first; details on demand). Right: the order, then one
 * panel with tabs for Follow-up, Sources and Claims, so nothing stacks or scrolls the
 * page. The component stays mounted while a follow-up runs (TriagePage), so the agent
 * keeps their place; only the thread shows the wait.
 */
export default function ResultView({ result, history = [], pending = null, onChooseCandidate, onFollowUp, busy, emailDate, onChangeOrder }) {
  const decision = result.recommendation ?? result.referral ?? null;
  const canAsk = Boolean(result.session_id) && ['found', 'partial'].includes(result.status);

  return (
    <div className={styles.result}>
      <div className={styles.resultGrid}>
        <div className={styles.mainCol}>
          {result.recovered && (
            <p className={styles.mutedText} role="note">
              Reopened from the server. The original email is not stored (privacy); the saved result below is unchanged.
            </p>
          )}

          {/* Issue #60: the API keeps one verified order per session, so changing the
              order means triaging the same email again; this does it in one click. */}
          {onChangeOrder && (
            <p className={styles.mutedText} role="note">
              Picked the wrong order?{' '}
              <button type="button" className="btn" onClick={onChangeOrder} disabled={busy}>
                Choose a different order
              </button>
            </p>
          )}

          {result.status === 'ambiguous' && result.candidates?.length > 0 && (
            <CandidatePicker result={result} onChoose={onChooseCandidate} busy={busy} emailDate={emailDate} />
          )}

          {decision && <DecisionCard key={`${result.session_id}:${decision.summary}`} result={result} />}

          {!decision && !result.abstention && ['found', 'partial'].includes(result.status) && (
            <div className={`card ${styles.abstainCard}`}>
              <span className={styles.kicker}>Recommendation pending</span>
              <p>The assistant has not produced a policy-based recommendation for this complaint yet.</p>
            </div>
          )}

          {result.abstention && !decision && (
            <div className={`card ${styles.abstainCard}`}>
              <span className={styles.kicker}>{result.status === 'refused' ? 'Why this was refused' : 'No recommendation'}</span>
              <p>{result.abstention.reason}</p>
              {result.guardrail?.pii_masked?.length > 0 && (
                <p className={styles.mutedText}>Masked: {result.guardrail.pii_masked.join(', ')}</p>
              )}
            </div>
          )}

          {result.session_id && result.status === 'ambiguous' && !result.candidates?.length && (
            <ReplyBox question={result.clarification?.question} hint={result.clarification?.hint} onReply={onFollowUp} busy={busy} />
          )}

          {result.conflicts?.length > 0 && <Conflicts conflicts={result.conflicts} />}

          {result.evidence?.length > 0 && <EvidenceList evidence={result.evidence} decision={decision} />}

          {result.limitations?.length > 0 && (
            <details className={styles.limitations}>
              <summary className={styles.limitSummary}>Limitations ({result.limitations.length})</summary>
              <ul>
                {result.limitations.map((l) => (
                  <li key={l}>{l}</li>
                ))}
              </ul>
            </details>
          )}
        </div>

        <aside className={styles.sideCol} aria-label="Case details and follow-up">
          {result.order && <OrderCard order={result.order} />}
          <SidePanel
            key={result.session_id ?? 'no-session'}
            result={result}
            history={history}
            pending={pending}
            hasDecision={Boolean(decision)}
            canAsk={canAsk}
            onFollowUp={onFollowUp}
            busy={busy}
          />
        </aside>
      </div>
    </div>
  );
}

/* ---------- decision ---------- */

function DecisionCard({ result }) {
  const [tab, setTab] = useState('internal');
  const isRec = Boolean(result.recommendation);
  const d = result.recommendation ?? result.referral;
  const tabId = (t) => `decision-tab-${t}`;
  const panelId = (t) => `decision-panel-${t}`;
  const tabs = [
    ['internal', 'Internal triage'],
    ['reply', 'Suggested customer reply'],
  ];

  return (
    <div className={`card ${styles.recCard} ${styles.decisionCard}`}>
      <div className={styles.tabs} role="tablist" aria-label="Decision views">
        {tabs.map(([key, label]) => (
          <button
            key={key}
            type="button"
            role="tab"
            id={tabId(key)}
            aria-selected={tab === key}
            aria-controls={panelId(key)}
            tabIndex={tab === key ? 0 : -1}
            className={`${styles.tab} ${tab === key ? styles.tabActive : ''}`}
            onClick={() => setTab(key)}
            onKeyDown={(e) => {
              if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
                const next = tab === 'internal' ? 'reply' : 'internal';
                setTab(next);
                document.getElementById(tabId(next))?.focus();
              }
            }}
          >
            {label}
          </button>
        ))}
      </div>

      {/* Both panels stay mounted (hidden when inactive), so the agent's edits to
          the reply draft survive a look at the internal triage (#111 review). */}
      <div role="tabpanel" id={panelId('internal')} aria-labelledby={tabId('internal')} hidden={tab !== 'internal'}>
        {isRec ? <RecommendationBody rec={d} /> : <ReferralBody referral={d} />}
        <VerificationStrip result={result} />
        <p className={styles.recFoot}>Recommendation only. The assistant does not refund, message customers or change orders.</p>
      </div>
      <div role="tabpanel" id={panelId('reply')} aria-labelledby={tabId('reply')} hidden={tab !== 'reply'}>
        <ReplyDraft result={result} />
      </div>
    </div>
  );
}

function RecommendationBody({ rec }) {
  return (
    <>
      <div className={styles.recTop}>
        <span className={styles.kicker}>Recommended resolution · for CS to action</span>
        {rec.approval_required ? (
          <span className={`${styles.pill} ${styles.pillWarn}`}>
            <span aria-hidden="true">⚠</span> Needs approval: {rec.approver}
          </span>
        ) : (
          <span className={`${styles.pill} ${styles.pillGood}`}>
            <span aria-hidden="true">✓</span> Agent can action
          </span>
        )}
      </div>
      <div className={styles.recAction}>
        <span className={styles.recVerb}>{rec.action}</span>
        {rec.amount_sgd != null && rec.amount_sgd > 0 && <span className={styles.recAmount}>S${rec.amount_sgd.toFixed(2)}</span>}
      </div>
      <p className={styles.recSummary}>{rec.summary}</p>
      <p className={styles.recWhy}>
        <strong>Why: </strong>
        {rec.rationale} <CitationRefs ids={rec.citations} />
      </p>
    </>
  );
}

function ReferralBody({ referral }) {
  return (
    <>
      <div className={styles.recTop}>
        <span className={styles.kicker}>Customer service referral</span>
        <span className={`${styles.pill} ${styles.pillWarn}`}>
          <span aria-hidden="true">↗</span> Refer to CS
        </span>
      </div>
      <div className={styles.recAction}>
        <span className={styles.recVerb}>Refer</span>
      </div>
      <p className={styles.recSummary}>
        {referral.summary} <CitationRefs ids={referral.citations} />
      </p>
      {referral.rationale && (
        <p className={styles.recWhy}>
          <strong>Why: </strong>
          {referral.rationale}
        </p>
      )}
    </>
  );
}

// One scannable line: what was checked and how it came out (icon + word, never colour alone).
function VerificationStrip({ result }) {
  const items = [];
  if (result.order) {
    items.push({ key: 'order', label: `Order ${String(result.order.system_version).toUpperCase()}-${result.order.order_id}`, status: 'found' });
  }
  for (const ev of result.evidence ?? []) {
    items.push({ key: ev.key, label: CHECK_LABEL[ev.key] ?? ev.title, status: ev.status });
  }
  if (items.length === 0) return null;
  return (
    <ul className={styles.checkStrip} aria-label="What we checked">
      {items.map((it) => (
        <li key={it.key} className={`${styles.checkItem} ${styles[`check_${it.status}`] ?? ''}`}>
          <span aria-hidden="true">{EVIDENCE_ICON[it.status] ?? '•'}</span> {it.label}
          <span className="visually-hidden"> — {EVIDENCE_TEXT[it.status] ?? it.status}</span>
        </li>
      ))}
    </ul>
  );
}

// At most two markers per sentence: enough to trace, not cluttering the email.
const cite = (ids) => (ids?.length ? ` ${ids.slice(0, 2).map((n) => `[${n}]`).join('')}` : '');
const sgd = (n) => `S$${Number(n).toFixed(2)}`;

// What the customer is told, in customer words. The agent-facing summary
// ("verify payment before acting") stays on the Internal triage tab.
// Nothing is promised that has not happened yet (#111 review): a refund still
// needs payment verification (and approval where required), and a referral is
// made by the agent, not by the app.
function outcomeLines(result) {
  const rec = result.recommendation;
  const ref = result.referral;
  if (ref) {
    return [`Our records show this case needs a further check by our customer service team.${cite(ref.citations)} We will update you once that check is done.`];
  }
  if (rec && /^refund/i.test(rec.action ?? '')) {
    const amount = rec.amount_sgd > 0 ? ` of ${sgd(rec.amount_sgd)}` : '';
    const lines = [`Based on our records, this order may qualify for a refund${amount}.${cite(rec.citations)}`];
    const steps = rec.approval_required ? 'verify your payment and obtain an internal approval' : 'verify your payment';
    lines.push(`Before we can confirm it, we need to ${steps}. We will update you once this is done.`);
    if (!amount) lines.push('We will also confirm the amount with you.');
    return lines;
  }
  if (rec && /apolog/i.test(rec.action ?? '')) {
    return [`We have checked the delivery record for this order, and we are sorry it did not arrive as promised.${cite(rec.citations)}`];
  }
  // Other actions (e.g. re-delivery): the summary, for the agent to reword.
  return [`We have checked the delivery record for this order. ${(rec ?? ref).summary}${cite((rec ?? ref).citations)}`];
}

// Draft built only from verified fields on the result. No customer name: the sender
// is not yet confirmed as the order's customer (PDPA).
function buildReplyDraft(result) {
  const order = result.order;
  const lines = ['Dear customer,', ''];
  if (order) {
    const due = order.promised_date ? `, which was due on ${order.promised_date}` : '';
    lines.push(`Thank you for contacting Merlion Express about order ${order.order_id}${due}.${cite(order.citations)}`);
  } else {
    lines.push('Thank you for contacting Merlion Express about your delivery.');
  }
  for (const line of outcomeLines(result)) lines.push('', line);
  if (!result.referral) lines.push('', 'Please let us know if there is anything else we can help with.');
  lines.push('', 'Kind regards,', 'Merlion Express Customer Service');
  return lines.join('\n');
}

function ReplyDraft({ result }) {
  const [text, setText] = useState(() => buildReplyDraft(result));
  const [copied, setCopied] = useState(false);
  const areaRef = useRef(null);
  const timer = useRef(null);

  useEffect(() => {
    const t = timer;
    return () => clearTimeout(t.current);
  }, []);

  async function copy() {
    let ok;
    try {
      await navigator.clipboard.writeText(text);
      ok = true;
    } catch {
      // Clipboard API blocked (e.g. plain http): fall back to selecting the text.
      areaRef.current?.select();
      ok = Boolean(document.execCommand?.('copy'));
    }
    if (!ok) return; // text stays selected, so Ctrl+C still works
    setCopied(true);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setCopied(false), 2000);
  }

  return (
    <div className={styles.replyDraft}>
      {result.order?.customer && (
        <p className={styles.identityWarn} role="note">
          <span aria-hidden="true">⚠</span> Confirm sender identity before sending customer details.
        </p>
      )}
      <label htmlFor="reply-draft" className={styles.kicker}>
        Draft reply · edit before sending
      </label>
      <textarea id="reply-draft" ref={areaRef} className={styles.replyArea} rows={9} value={text} onChange={(e) => setText(e.target.value)} />
      <div className={styles.replyActions}>
        <p className={styles.mutedText}>
          [n] markers point to the Sources list. Remove them before sending if the customer does not need them.
        </p>
        <button type="button" className="btn btn-primary" onClick={copy} title="Copies the draft so you can paste it into your email">
          {copied ? 'Copied!' : 'Reply'}
        </button>
        <span className="visually-hidden" aria-live="polite">
          {copied ? 'Reply copied to the clipboard' : ''}
        </span>
      </div>
    </div>
  );
}

/* ---------- clarification ---------- */

// Plain-language gap between an order's creation and the email (Issue #60).
const describeGap = (d) => {
  if (d === 0) return 'Created on the email date';
  const n = Math.abs(d);
  return `Created ${n} day${n === 1 ? '' : 's'} ${d > 0 ? 'before' : 'after'} the email`;
};

function CandidatePicker({ result, onChoose, busy, emailDate }) {
  // Days from each candidate's creation to the email; the smallest
  // non-negative gap is flagged so the agent can spot the likely order.
  const gaps = result.candidates.map((c) => daysBefore(c.created, emailDate));
  const known = gaps.filter((g) => g !== null && g >= 0);
  const closest = known.length > 0 ? Math.min(...known) : null; // John's PR #64 review: mark even when only one date is known
  return (
    <div className={`card ${styles.clarifyCard}`}>
      <span className={styles.kicker}>Clarification needed</span>
      <p className={styles.clarifyQ}>{result.clarification?.question}</p>
      {result.clarification?.hint && <p className={styles.mutedText}>{result.clarification.hint}</p>}
      <div className={styles.candidates}>
        {result.candidates.map((c, i) => (
          <div key={`${c.system_version}-${c.order_id}`} className={styles.candidate}>
            <div className={styles.candidateHead}>
              <code className={styles.sysTag}>{c.system_version.toUpperCase()}</code>
              <strong>Order {c.order_id}</strong>
              <CitationRefs ids={c.citations} />
            </div>
            <dl className={styles.facts}>
              <dt>Created</dt>
              <dd>{show(c.created)}</dd>
              <dt>Status</dt>
              <dd>{show(c.status)}</dd>
              <dt>Zone</dt>
              <dd>{show(c.zone)}</dd>
              <dt>Postal</dt>
              <dd>{show(c.postal_code)}</dd>
            </dl>
            {gaps[i] !== null && (
              <p className={styles.mutedText}>
                {describeGap(gaps[i])}
                {gaps[i] === closest && <strong> · closest to the email date</strong>}
              </p>
            )}
            <p className={styles.mutedText}>{c.evidence_for}</p>
            <button type="button" className="btn" disabled={busy} onClick={() => onChoose(c)}>
              It is this {c.system_version.toUpperCase()} order
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}

function Conflicts({ conflicts }) {
  return (
    <section className={`card ${styles.conflictCard}`} aria-label="Conflicting sources">
      <span className={styles.kicker}>
        <span aria-hidden="true">⚠</span> Sources disagree — shown side by side, not resolved silently
      </span>
      {conflicts.map((c) => (
        <div key={c.field} className={styles.conflict}>
          <strong>{c.field}</strong>
          <div className={styles.conflictValues}>
            {c.values.map((v) => (
              <div key={v.source} className={styles.conflictValue}>
                <span className={styles.conflictBig}>{v.value}</span>
                <span className={styles.mutedText}>
                  {v.source} <CitationRefs ids={[v.citation]} />
                </span>
              </div>
            ))}
          </div>
          <p className={styles.mutedText}>{c.note}</p>
        </div>
      ))}
    </section>
  );
}

// Most relevant first: evidence the decision cites, then by how much it tells us.
const STATUS_RANK = { found: 0, partial: 1, ambiguous: 2, failed: 3, not_found: 4 };

function EvidenceList({ evidence, decision }) {
  const cited = new Set(decision?.citations ?? []);
  const score = (ev) => ((ev.citations ?? []).some((n) => cited.has(n)) ? 0 : 10) + (STATUS_RANK[ev.status] ?? 5);
  const ranked = [...evidence].sort((a, b) => score(a) - score(b));
  const shown = ranked.filter((ev) => ev.status !== 'not_found');
  const missing = ranked.filter((ev) => ev.status === 'not_found');
  return (
    <section aria-label="Evidence">
      <h3 className={styles.h3}>Evidence</h3>
      <ul className={styles.evList}>
        {shown.map((ev) => (
          <EvidenceRow key={ev.key} ev={ev} />
        ))}
        {missing.length > 0 && <MissingRow items={missing} />}
      </ul>
    </section>
  );
}

// One line per source of evidence; facts, chart and notes open on demand.
function EvidenceRow({ ev }) {
  const [open, setOpen] = useState(false);
  const hasMore = ev.facts?.length > 0 || ev.gps?.length > 0 || Boolean(ev.note);
  return (
    <li className={`${styles.evRow} ${styles[`ev_${ev.status}`] ?? ''}`}>
      <button type="button" className={styles.evRowHead} aria-expanded={open} onClick={() => setOpen((o) => !o)} disabled={!hasMore}>
        <span className={styles.evIcon} aria-hidden="true">
          {EVIDENCE_ICON[ev.status] ?? '•'}
        </span>
        <span className={styles.evRowTitle}>{ev.title}</span>
        <span className={styles.evRowStatus}>{EVIDENCE_TEXT[ev.status] ?? ev.status}</span>
        <span className={`${styles.evRowSummary} ${open ? styles.evRowSummaryOpen : ''}`}>{ev.summary}</span>
        {hasMore && (
          <span className={styles.evRowMore} aria-hidden="true">
            {open ? 'Hide' : 'Details'}
          </span>
        )}
      </button>
      <span className={styles.evRowRefs}>
        <CitationRefs ids={ev.citations} />
      </span>
      {open && (
        <div className={styles.evRowBody}>
          {ev.facts?.length > 0 && (
            <dl className={styles.facts}>
              {ev.facts.map(([k, v]) => (
                <div key={k} className={styles.factRow}>
                  <dt>{k}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
            </dl>
          )}
          {ev.gps?.length > 0 && <GpsTimeline points={ev.gps} deliveredAt={ev.deliveredAt} deliveredIndex={ev.deliveredIndex} reference={ev.reference} />}
          {ev.note && <p className={styles.mutedText}>{ev.note}</p>}
        </div>
      )}
    </li>
  );
}

// Everything "not on file" shares one line; the reasons open on demand.
function MissingRow({ items }) {
  const [open, setOpen] = useState(false);
  return (
    <li className={`${styles.evRow} ${styles.ev_not_found}`}>
      <button type="button" className={styles.evRowHead} aria-expanded={open} onClick={() => setOpen((o) => !o)}>
        <span className={styles.evIcon} aria-hidden="true">
          ∅
        </span>
        <span className={styles.evRowTitle}>Not on file</span>
        <span className={styles.evRowStatus}>{items.length}</span>
        <span className={styles.evRowSummary}>{items.map((ev) => ev.title).join(' · ')}</span>
        <span className={styles.evRowMore} aria-hidden="true">
          {open ? 'Hide' : 'Details'}
        </span>
      </button>
      {open && (
        <div className={styles.evRowBody}>
          <ul className={styles.claims}>
            {items.map((ev) => (
              <li key={ev.key}>
                <strong>{ev.title}:</strong> {ev.summary} <CitationRefs ids={ev.citations} />
              </li>
            ))}
          </ul>
        </div>
      )}
    </li>
  );
}

const show = (v) => (v === null || v === undefined || v === '' ? 'Not available' : v);

/* ---------- side column ---------- */

function OrderCard({ order }) {
  const facts = [
    ['Order no.', order.order_id],
    ['Promised', order.promised_date],
    ['Order date', order.created],
    ['Ops zone', order.zone],
    ['Postal code', order.postal_code],
    ['Driver', order.driver_code],
  ];
  return (
    <div className={`card ${styles.orderCard}`}>
      <h3 className={styles.h3}>
        Order <code className={styles.sysTag}>{order.system_version.toUpperCase()}</code> <CitationRefs ids={order.citations} />
      </h3>
      <dl className={styles.orderFacts}>
        <div className={styles.orderFactWide}>
          <dt>Customer</dt>
          <dd>{show(order.customer)}</dd>
        </div>
        {facts.map(([k, v]) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd>{show(v)}</dd>
          </div>
        ))}
      </dl>
      {order.customer && (
        <p className={styles.identityWarn} role="note">
          <span aria-hidden="true">⚠</span> From order records. Confirm the sender is this customer before sharing details.
        </p>
      )}
    </div>
  );
}

// Follow-up, Sources and Claims share one panel with tabs, so opening one never
// pushes another off screen. A citation click opens the Sources tab (Citations.jsx).
function SidePanel({ result, history, pending, hasDecision, canAsk, onFollowUp, busy }) {
  const [tab, setTab] = useState(result.session_id ? 'follow' : 'sources');
  const claims = result.complaint?.claims ?? [];

  useEffect(() => {
    const show = () => setTab('sources');
    window.addEventListener('merlion:show-sources', show);
    return () => window.removeEventListener('merlion:show-sources', show);
  }, []);

  const tabs = [
    result.session_id && ['follow', 'Follow-up'],
    ['sources', `Sources (${result.citations?.length ?? 0})`],
    claims.length > 0 && ['claims', `Claims (${claims.length})`],
  ].filter(Boolean);
  const id = (t) => `side-tab-${t}`;
  const panel = (t) => `side-panel-${t}`;

  return (
    <section className={`card ${styles.sidePanel}`} aria-label="Case follow-up, sources and claims">
      <div className={styles.tabs} role="tablist" aria-label="Case panel">
        {tabs.map(([key, label]) => (
          <button
            key={key}
            type="button"
            role="tab"
            id={id(key)}
            aria-selected={tab === key}
            aria-controls={panel(key)}
            tabIndex={tab === key ? 0 : -1}
            className={`${styles.tab} ${tab === key ? styles.tabActive : ''}`}
            onClick={() => setTab(key)}
          >
            {label}
          </button>
        ))}
      </div>
      {result.session_id && (
        <div role="tabpanel" id={panel('follow')} aria-labelledby={id('follow')} hidden={tab !== 'follow'} className={styles.sideBody}>
          <FollowUpThread history={history} pending={pending} hasDecision={hasDecision} />
          {canAsk && <FollowUpBox onAsk={onFollowUp} busy={busy} />}
        </div>
      )}
      <div role="tabpanel" id={panel('sources')} aria-labelledby={id('sources')} hidden={tab !== 'sources'} className={styles.sideScroll}>
        <CitationList citations={result.citations} sessionId={result.session_id} />
      </div>
      {claims.length > 0 && (
        <div role="tabpanel" id={panel('claims')} aria-labelledby={id('claims')} hidden={tab !== 'claims'} className={styles.sideScroll}>
          <ul className={styles.claims}>
            {claims.map((c) => (
              <li key={c}>{c}</li>
            ))}
          </ul>
          <p className={styles.mutedText}>
            Source <CitationRefs ids={result.complaint.citations} />
          </p>
        </div>
      )}
    </section>
  );
}

const WHO = { user: 'You', assistant: 'Triage assistant' };

function FollowUpThread({ history, pending, hasDecision }) {
  const listRef = useRef(null);

  // Scroll only this list to its newest message. Setting scrollTop on the list (not
  // scrollIntoView, which also scrolls the page) keeps the rest of the screen still.
  useEffect(() => {
    const el = listRef.current;
    if (!el) return;
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    el.scrollTo({ top: el.scrollHeight, behavior: reduce ? 'auto' : 'smooth' });
  }, [history.length, pending]);

  return (
    <div className={styles.threadWrap}>
      <ol ref={listRef} className={styles.thread} role="log" aria-live="polite" aria-label="Case follow-up thread">
        {history.length === 0 && !pending && <li className={styles.msgSystem}>Ask about this case below. Answers stay in this thread.</li>}
        {history.map((m, i) =>
          m.role === 'system' ? (
            <li key={`${i}-${m.at}`} className={styles.msgSystem}>
              {m.text}
            </li>
          ) : (
            <li key={`${i}-${m.at}`} className={`${styles.msg} ${m.role === 'user' ? styles.msgUser : styles.msgAssistant}`}>
              <span className={styles.msgWho}>{WHO[m.role] ?? m.role}</span>
              <span className={styles.msgText}>{m.text}</span>
              {m.role === 'assistant' && isCannotAnswer(m.text) && <span className={styles.msgHelp}>{answerHelp(hasDecision)}</span>}
            </li>
          ),
        )}
        {pending && (
          <>
            <li className={`${styles.msg} ${styles.msgUser}`}>
              <span className={styles.msgWho}>You</span>
              <span className={styles.msgText}>{pending}</span>
            </li>
            <li className={`${styles.msg} ${styles.msgAssistant} ${styles.msgPending}`}>
              <span className={styles.spinnerSm} aria-hidden="true" />
              <span className={styles.msgText}>Checking the saved evidence…</span>
            </li>
          </>
        )}
      </ol>
    </div>
  );
}

function ReplyBox({ question, hint, onReply, busy }) {
  const [text, setText] = useState('');
  function submit(e) {
    e.preventDefault();
    if (!text.trim()) return;
    onReply(text.trim());
    setText('');
  }
  return (
    <form className={`card ${styles.clarifyCard}`} onSubmit={submit}>
      <label htmlFor="reply" className={styles.kicker}>
        Clarification needed — reply in this session
      </label>
      <p className={styles.clarifyQ}>{question ?? 'More information is needed.'}</p>
      {hint && <p className={styles.mutedText}>{hint}</p>}
      <div className={styles.followRow} style={{ marginTop: 'var(--space-3)' }}>
        <input id="reply" value={text} onChange={(e) => setText(e.target.value)} placeholder="e.g. The order number is 98101" disabled={busy} />
        <button type="submit" className="btn btn-primary" disabled={busy || !text.trim()}>
          Send reply
        </button>
      </div>
    </form>
  );
}

const SUGGESTIONS = [
  'Why this recommendation?',
  'What should I do next?',
  'Does this need approval?',
  'Was the POD checked?',
  'What time was the GPS ping?',
  'What does the rate card say?',
];

function FollowUpBox({ onAsk, busy }) {
  const [text, setText] = useState('');
  const inputRef = useRef(null);
  const asked = useRef(false);

  // The input is disabled while the answer loads; give focus back afterwards
  // without moving the page.
  useEffect(() => {
    if (!busy && asked.current) {
      asked.current = false;
      inputRef.current?.focus({ preventScroll: true });
    }
  }, [busy]);

  function ask(q) {
    asked.current = true;
    onAsk(q);
  }

  function submit(e) {
    e.preventDefault();
    if (!text.trim()) return;
    ask(text.trim());
    setText('');
  }

  return (
    <form className={styles.followBox} onSubmit={submit}>
      <label htmlFor="follow-up" className="visually-hidden">
        Ask a follow-up about this case
      </label>
      <div className={styles.followRow}>
        <input
          id="follow-up"
          ref={inputRef}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Ask about this case, e.g. Why this recommendation?"
          disabled={busy}
        />
        <button type="submit" className="btn btn-primary" disabled={busy || !text.trim()}>
          Ask
        </button>
      </div>
      <div className={styles.chips}>
        {SUGGESTIONS.map((s) => (
          <button key={s} type="button" className={styles.chip} disabled={busy} onClick={() => ask(s)}>
            {s}
          </button>
        ))}
      </div>
    </form>
  );
}
