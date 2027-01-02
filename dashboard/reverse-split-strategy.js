(function (global) {
  'use strict';

  const ROOT = 'data/reverse_split_strategy/';
  const UNIFIED_URL = 'short-unified/data.json';
  const PILOT_API = '/api/v2/portfolio/rs-pilot';
  const ANNOUNCE_HEALTH_API = '/api/v1/reverse-splits/health';
  const WINDOWS = [5, 20, 60, 120, 252];
  const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

  const sections = [
    ['overview', '1. Overview'],
    ['method', '2. Method & Parameters'],
    ['execution', '3. Execution & Borrow'],
    ['drilldown', '4. Daily Drill-Down'],
  ];

  // Backward-compatible route mapper: collapses all 14 legacy hashes into the 4 unified tabs + optional auto-opened drawer
  function mapRouteSection(raw) {
    const s = String(raw || 'overview').toLowerCase();
    if (['overview', 'backtest', 'results'].includes(s)) return { tab: 'overview', drawer: '' };
    if (['method', 'assumptions', 'rules', 'comparisons', 'research', 'studies'].includes(s)) return { tab: 'method', drawer: '' };
    if (['execution', 'borrow', 'metrics'].includes(s)) return { tab: 'execution', drawer: s === 'execution' ? 'ny4_live' : '' };
    if (s === 'live') return { tab: 'drilldown', drawer: 'live_announcements' };
    if (s === 'shadow') return { tab: 'drilldown', drawer: 'shadow_tracker' };
    if (s === 'priorities') return { tab: 'drilldown', drawer: 'book_priorities' };
    if (s === 'replay') return { tab: 'drilldown', drawer: 'book_replay' };
    if (['drilldown', 'trades', 'screen', 'provenance'].includes(s)) return { tab: 'drilldown', drawer: '' };
    return { tab: 'overview', drawer: '' };
  }

  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const finite = v => typeof v === 'number' && Number.isFinite(v);
  const money = (v, d = 0) => finite(v) ? `${v < 0 ? '−' : ''}$${Math.abs(v).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d })}` : '—';
  const smoney = (v, d = 0) => finite(v) ? `${v < 0 ? '−' : v > 0 ? '+' : ''}$${Math.abs(v).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d })}` : '—';
  const num = (v, d = 0) => finite(v) ? v.toLocaleString('en-US', { maximumFractionDigits: d }) : '—';
  const pct = v => finite(v) ? `${(v * 100).toFixed(2)}%` : '—';
  const pct100 = (v, d = 1) => finite(v) ? `${v.toFixed(d)}%` : '—';
  const ratio = v => finite(v) ? v.toFixed(2) : '—';
  const price = v => finite(v) ? money(v, v < 1 ? 4 : 3) : '—';
  const words = v => String(v ?? '').replaceAll('_', ' ');
  const tone = v => finite(v) ? (v < 0 ? 'rss-negative' : v > 0 ? 'rss-positive' : '') : '';

  async function checked(file, expected) {
    if (!/^[a-zA-Z0-9_.-]+\.json$/.test(file)) throw new Error('Invalid strategy snapshot name.');
    const response = await fetch(ROOT + file, { cache: 'no-cache' });
    if (!response.ok) throw new Error(`Strategy snapshot unavailable (${response.status}).`);
    const bytes = await response.arrayBuffer();
    if (expected) {
      if (!global.crypto?.subtle) throw new Error('Open the secure dashboard to verify this strategy snapshot.');
      const hash = Array.from(new Uint8Array(await global.crypto.subtle.digest('SHA-256', bytes)), x => x.toString(16).padStart(2, '0')).join('');
      if (hash !== expected) throw new Error('Strategy files are from different builds. Reload after the update finishes.');
    }
    return JSON.parse(new TextDecoder().decode(bytes));
  }

  function chart(points, field, label, { bars = false } = {}) {
    const valid = (points || []).filter(p => finite(p[field]));
    if (!valid.length) return '<p>No marked observations.</p>';
    const w = 720, h = 220, L = 74, R = 18, T = 16, B = 30, values = valid.map(p => p[field]);
    let lo = Math.min(0, ...values), hi = Math.max(0, ...values);
    if (lo === hi) hi = lo + 1;
    const x = i => L + i / Math.max(1, valid.length - 1) * (w - L - R);
    const y = v => T + (hi - v) / (hi - lo) * (h - T - B);
    const ticks = [0, 0.5, 1].map(q => {
      const v = lo + (hi - lo) * q;
      return `<line x1="${L}" x2="${w - R}" y1="${y(v)}" y2="${y(v)}" class="rss-grid"/><text x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${esc(money(v))}</text>`;
    }).join('');
    const body = bars
      ? valid.map((p, i) => `<rect x="${x(i) - Math.max(1, (w - L - R) / valid.length * 0.35)}" y="${Math.min(y(0), y(p[field]))}" width="${Math.max(1, (w - L - R) / valid.length * 0.7)}" height="${Math.max(0.8, Math.abs(y(p[field]) - y(0)))}" class="${p[field] < 0 ? 'rss-loss-bar' : 'rss-gain-bar'}"/>`).join('')
      : `<path d="${valid.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(2)},${y(p[field]).toFixed(2)}`).join(' ')}" class="rss-line"/>`;
    return `<figure><figcaption>${esc(label)}</figcaption><svg viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(label)}">${ticks}${body}<text x="${L}" y="${h - 5}">${esc(valid[0].date || valid[0].day || valid[0].month)}</text><text x="${w - R}" y="${h - 5}" text-anchor="end">${esc(valid.at(-1).date || valid.at(-1).day || valid.at(-1).month)}</text></svg></figure>`;
  }

  function formatMetric(k, v) {
    if (v === null || v === undefined) return 'Unavailable';
    if (typeof v === 'boolean') return v ? 'Yes' : 'No';
    if (typeof v !== 'number') return esc(words(v));
    if (/(pnl|cost|fees|proceeds|liability|margin|exposure|equity|dollars|settlement_tail_accrual|position$|winner$|loser$|raw_target|entry_dollars|^(worst|best)_(day|trade|month)$|^median_month$|^mean_monthly|^common_mean_monthly|^nav_for_)/.test(k) && !/(positions|ratio|sessions|children|entries|breach|return|names|applied)/.test(k)) return money(v, 2);
    if (/(return|win_rate|cagr|worst_adverse|borrow_apr|profit_share)/.test(k) && !/(dollars|positions|sessions)/.test(k)) return pct(v);
    return num(v, 4);
  }

  function csv(rows) {
    const sample = rows && rows[0] ? Object.keys(rows[0]) : ['ticker', 'company', 'net_pnl'];
    const fields = sample.includes('entry_notional')
      ? ['ticker', 'company', 'entry_date', 'planned_exit', 'exit_date', 'event_date', 'ordinal', 'score', 'score_multiplier', 'coverage_source', 'entry_fill', 'entry_shares', 'entry_notional', 'gross_pnl', 'execution_cost', 'commission_and_fees', 'borrow_cost', 'net_pnl', 'net_return', 'remaining_nominal_shares', 'open_liability', 'status']
      : sample;
    const cell = v => {
      let s = String(v ?? '');
      if (typeof v === 'string' && /^[\s]*[=+@\-]/.test(s)) s = "'" + s;
      return '"' + s.replaceAll('"', '""') + '"';
    };
    return [fields.map(cell).join(','), ...(rows || []).map(r => fields.map(k => cell(r[k])).join(','))].join('\r\n');
  }

  // SPX-0DTE One-Function Live Trailing Windows: never print a partial live window 4 times!
  function computeLiveTrailingWindows(sessions) {
    const out = {};
    if (!Array.isArray(sessions) || !sessions.length) {
      for (const w of WINDOWS) out[String(w)] = { window: w, status: 'unavailable', available_sessions: 0, needed_more: w };
      return out;
    }
    const ordered = sessions.slice().sort((a, b) => String(a.day).localeCompare(String(b.day)));
    const reconciled = ordered.filter(r => ['no_fill', 'closed', 'fees_pending'].includes(r.state));
    const nTotal = reconciled.length;
    let partialEmitted = false;
    for (const w of WINDOWS) {
      if (nTotal < w) {
        if (!partialEmitted && nTotal > 0) {
          partialEmitted = true;
          const closed = reconciled.filter(r => r.state === 'closed' && finite(r.pnl));
          const sold = closed.reduce((a, r) => a + (finite(r.entry) ? r.entry : 0), 0);
          const pnl = closed.reduce((a, r) => a + r.pnl, 0);
          out[String(w)] = {
            window: w,
            status: 'partial',
            available_sessions: nTotal,
            needed_more: w - nTotal,
            closed_trades: closed.length,
            pnl_usd: pnl,
            return_on_sold_pct: sold > 0 ? (pnl / sold) * 100 : null,
          };
        } else {
          out[String(w)] = { window: w, status: 'insufficient', available_sessions: nTotal, needed_more: w - nTotal };
        }
      } else {
        const slice = reconciled.slice(-w);
        const closed = slice.filter(r => r.state === 'closed' && finite(r.pnl));
        const sold = closed.reduce((a, r) => a + (finite(r.entry) ? r.entry : 0), 0);
        const pnl = closed.reduce((a, r) => a + r.pnl, 0);
        out[String(w)] = {
          window: w,
          status: 'complete',
          available_sessions: w,
          needed_more: 0,
          closed_trades: closed.length,
          pnl_usd: pnl,
          return_on_sold_pct: sold > 0 ? (pnl / sold) * 100 : null,
        };
      }
    }
    return out;
  }

  function dualChartSvg(runA, runB, costMode) {
    const ptsA = runA?.daily || [];
    const ptsB = runB?.daily || [];
    if (!ptsA.length) return '<p>No daily equity series available.</p>';
    const W = 740, H = 240, L = 70, R = 18, T = 16, B = 28;
    const key = costMode === 'stress' ? 'stress' : 'base';
    const valsA = ptsA.map(d => d[key]);
    const valsB = ptsB.map(d => d[key]);
    let lo = Math.min(0, ...valsA, ...valsB), hi = Math.max(0, ...valsA, ...valsB);
    if (hi - lo < 1) hi = lo + 100;
    const x = (i, len) => L + (i / Math.max(1, len - 1)) * (W - L - R);
    const y = v => T + ((hi - v) / (hi - lo)) * (H - T - B);
    const path = (arr) => arr.map((v, i) => `${i ? 'L' : 'M'}${x(i, arr.length).toFixed(1)},${y(v).toFixed(1)}`).join(' ');
    const ticks = [0, 0.5, 1].map(q => {
      const v = lo + (hi - lo) * q;
      return `<line x1="${L}" x2="${W - R}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}" class="rss-grid"/><text x="${L - 8}" y="${(y(v) + 4).toFixed(1)}" text-anchor="end">${esc(money(v, 0))}</text>`;
    }).join('');
    return `<figure>
      <figcaption>Cumulative ${costMode === 'stress' ? 'Stressed' : 'Base'} Net P&amp;L — <strong style="color:#40bad5">${esc(runA.label)}</strong> vs <strong style="color:#91a1b5">${esc(runB ? runB.label : 'None')}</strong></figcaption>
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Cumulative net profit comparison">
        ${ticks}
        <line x1="${L}" x2="${W - R}" y1="${y(0).toFixed(1)}" y2="${y(0).toFixed(1)}" stroke="#475569" stroke-width="1"/>
        ${valsB.length ? `<path d="${path(valsB)}" fill="none" stroke="#91a1b5" stroke-width="1.6" stroke-dasharray="4,3"/>` : ''}
        <path d="${path(valsA)}" fill="none" stroke="#40bad5" stroke-width="2.4"/>
        <text x="${L}" y="${H - 6}">${esc(ptsA[0].day)}</text>
        <text x="${W - R}" y="${H - 6}" text-anchor="end">${esc(ptsA.at(-1).day)}</text>
      </svg>
    </figure>`;
  }

  function pipelineDiagramSvg(layer) {
    const dim = (tag) => (layer === 'all' || layer === tag) ? '1' : '0.18';
    return `<svg viewBox="0 0 920 215" role="img" aria-label="Reverse-split pre-open to session-5 lifecycle architecture" style="background:var(--bg-tertiary,#172231);border:1px solid var(--rss-line,#243245);border-radius:10px;padding:8px">
      <g opacity="${dim('freeze')}">
        <rect x="14" y="20" width="166" height="122" rx="8" fill="#131a26" stroke="#58a6ff" stroke-width="1.8"/>
        <text x="24" y="40" fill="#58a6ff" font-size="11" font-weight="700">1. T-1 → 09:25 ET FREEZE</text>
        <text x="24" y="59" fill="#e6edf6" font-size="11">• SEC 8-K/6-K + Nasdaq/NYSE</text>
        <text x="24" y="76" fill="#e6edf6" font-size="11">• 2+ split &amp; &gt;=$500k US vol</text>
        <text x="24" y="93" fill="#e6edf6" font-size="11">• IBKR usa.txt APR &lt;=100%</text>
        <text x="24" y="110" fill="#e6edf6" font-size="11">• Veto M&amp;A / Ch.11 / no-shelf</text>
        <text x="24" y="128" fill="#79c8a5" font-size="10.5">Frozen receipt before 09:25</text>
      </g>
      <line x1="180" y1="81" x2="202" y2="81" stroke="#58a6ff" stroke-width="2" opacity="${dim('freeze')}"/>
      <g opacity="${dim('entry')}">
        <rect x="202" y="20" width="174" height="122" rx="8" fill="#131a26" stroke="#40bad5" stroke-width="1.8"/>
        <text x="212" y="40" fill="#40bad5" font-size="11" font-weight="700">2. 09:30:02 BOUNDED ENTRY</text>
        <text x="212" y="59" fill="#e6edf6" font-size="11">• Skip opening auction second</text>
        <text x="212" y="76" fill="#e6edf6" font-size="11">• 5% lit vol (1% SSR / NBB+1)</text>
        <text x="212" y="93" fill="#e6edf6" font-size="11">• Require &gt;=1 sh fill in min 1</text>
        <text x="212" y="110" fill="#e6edf6" font-size="11">• v2: 15m peg &gt;=0.96× open</text>
        <text x="212" y="128" fill="#79c8a5" font-size="10.5">Client 60 · RSLIVE| · disconnect</text>
      </g>
      <line x1="376" y1="81" x2="398" y2="81" stroke="#40bad5" stroke-width="2" opacity="${dim('entry')}"/>
      <g opacity="${dim('borrow')}">
        <rect x="398" y="20" width="168" height="122" rx="8" fill="#131a26" stroke="#d29922" stroke-width="1.8"/>
        <text x="408" y="40" fill="#d29922" font-size="11" font-weight="700">3. T+1 LOAN &amp; FIXED HOLD</text>
        <text x="408" y="59" fill="#e6edf6" font-size="11">• Fixed shares (0 rebalancing)</text>
        <text x="408" y="76" fill="#e6edf6" font-size="11">• Zero price stops (0)</text>
        <text x="408" y="93" fill="#e6edf6" font-size="11">• ceil(1.02×mark) / 360 carry</text>
        <text x="408" y="110" fill="#e6edf6" font-size="11">• &gt;300% APR → next-open exit</text>
        <text x="408" y="128" fill="#d29922" font-size="10.5">4×–6× squeeze reserve held</text>
      </g>
      <line x1="566" y1="81" x2="588" y2="81" stroke="#d29922" stroke-width="2" opacity="${dim('borrow')}"/>
      <g opacity="${dim('cover')}">
        <rect x="588" y="20" width="160" height="122" rx="8" fill="#131a26" stroke="#3fb950" stroke-width="1.8"/>
        <text x="598" y="40" fill="#3fb950" font-size="11" font-weight="700">4. SESSION 5 COVER</text>
        <text x="598" y="59" fill="#e6edf6" font-size="11">• Final-minute BUY-only ticket</text>
        <text x="598" y="76" fill="#e6edf6" font-size="11">• Reconcile exact broker short</text>
        <text x="598" y="93" fill="#e6edf6" font-size="11">• Partial cover retains slot</text>
        <text x="598" y="110" fill="#e6edf6" font-size="11">• IBKR Flex HTTPS truth</text>
        <text x="598" y="128" fill="#3fb950" font-size="10.5">Never increases exposure</text>
      </g>
      <g opacity="${dim('shield')}">
        <rect x="764" y="20" width="142" height="122" rx="8" fill="#1b2f26" stroke="#3fb950" stroke-width="1.8"/>
        <text x="774" y="40" fill="#79c8a5" font-size="11" font-weight="700">5. SPX 0DTE SHIELDS</text>
        <text x="774" y="59" fill="#e6edf6" font-size="10.5">• Zero Gateway polling</text>
        <text x="774" y="76" fill="#e6edf6" font-size="10.5">• 1 attempt/day lock</text>
        <text x="774" y="93" fill="#e6edf6" font-size="10.5">• &lt;=2 quote lines released</text>
        <text x="774" y="110" fill="#e6edf6" font-size="10.5">• No reqGlobalCancel</text>
        <text x="774" y="128" fill="#79c8a5" font-size="10.5">Client 17 protected</text>
      </g>
      <rect x="14" y="156" width="892" height="44" rx="7" fill="#131a26" stroke="#243245" opacity="0.95"/>
      <text x="26" y="175" fill="#8aa0bd" font-size="11">BROKER TRUTH &amp; RECONCILIATION: Post-close accounting uses IBKR Flex over HTTPS (zero TWS/Gateway sockets) + zero-plug cash/liability check (Residual = $0.00).</text>
      <text x="26" y="191" fill="#8aa0bd" font-size="11">CONTAINMENT RULE: Any missing closing mark, changed contract, or overdue cover immediately blocks new admissions until operator-reconciled flat.</text>
    </svg>`;
  }

  let unifiedCache = null;
  async function loadUnifiedData() {
    if (!unifiedCache) {
      unifiedCache = fetch(UNIFIED_URL, { cache: 'no-cache' })
        .then(r => {
          if (!r.ok) throw new Error(`Unified strategy snapshot unavailable (${r.status}). Sign in as owner or wait for Pages deploy.`);
          return r.json();
        })
        .then(doc => {
          if (doc?.schema !== 'reverse_split_unified.v1' || doc.authority !== 'none' || doc.research_only !== true) {
            throw new Error('Unexpected unified reverse-split schema.');
          }
          return doc;
        })
        .catch(err => {
          unifiedCache = null;
          throw err;
        });
    }
    return unifiedCache;
  }

  const controllers = new WeakMap();

  function render() {
    return '<section class="rss" data-reverse-split-strategy><p role="status">Loading unified reverse-split backtest, parameter provenance, and live NY4 status…</p></section>';
  }

  async function attach(container, options = {}) {
    const host = container.matches?.('[data-reverse-split-strategy]') ? container : container.querySelector?.('[data-reverse-split-strategy]');
    if (!host || controllers.has(host)) return;

    const initialRoute = mapRouteSection(options.section);
    const state = {
      tab: initialRoute.tab,
      drawer: initialRoute.drawer,
      runId: 'paper_v2_5sleeve_1500',
      refId: 'live_ny4_repeat_1500',
      cost: 'stress',
      pipeLayer: 'all',
      expandedParam: 'entry_execution',
      query: '',
      sleeveFilter: '',
      yearFilter: '',
      outcomeFilter: '',
      sort: 'worst',
      selectedTrade: '',
      doc: null,
      docError: '',
      pilotHistory: null,
      pilotLive: null,
      announceHealth: null,
    };

    const disposeSubViews = () => {
      global.ReverseSplitLiveViz?.dispose?.(host);
      global.ReverseSplitShadowViz?.dispose?.(host);
      global.ReverseSplitExecutionViz?.dispose?.(host);
    };

    function topStripHtml() {
      const sessions = state.pilotHistory?.sessions || [];
      const closedLive = sessions.filter(r => r.state === 'closed' && finite(r.pnl));
      const noFillLive = sessions.filter(r => r.state === 'no_fill');
      const pendingLive = sessions.filter(r => r.state === 'fees_pending');
      const flaggedLive = sessions.filter(r => ['invalid', 'missing', 'unreconciled', 'overdue'].includes(r.state));
      const livePnl = closedLive.reduce((a, r) => a + r.pnl, 0);
      const hasLive = sessions.length > 0;

      const snap = state.pilotLive;
      const feedFresh = snap?.feed?.fresh === true;
      const openSlots = Array.isArray(snap?.positions) ? snap.positions.length : null;
      const annOk = state.announceHealth?.status === 'healthy' || state.announceHealth?.status === 'ok';

      const runs = state.doc?.runs || [];
      const curRun = runs.find(r => r.id === state.runId) || runs[0];
      const refRun = runs.find(r => r.id === state.refId) || runs[1] || runs[0];

      return `<div class="rsu-top-strip">
        <div class="rsu-live-row">
          <div>
            <p class="rsu-kicker">Settled Live Pilot P&amp;L · NY4 Client 60 (Read-Only View)</p>
            <div class="rsu-big-print ${hasLive ? tone(livePnl) : ''}">${hasLive ? smoney(livePnl, 2) : (state.pilotHistory === null ? 'Checking…' : '$0.00')}</div>
            <small>${hasLive
              ? `${closedLive.length} closed · ${noFillLive.length} quiet/no-fill · ${pendingLive.length ? pendingLive.length + ' fees pending (†) · ' : ''}${flaggedLive.length ? flaggedLive.length + ' flagged (*) · ' : ''}Last report ${esc(sessions[0]?.day || '—')}`
              : 'Live pilot ledger separates broker-reconciled fills from historical simulations; no live orders can be sent from this page.'}</small>
          </div>
          <div class="rsu-live-meta">
            <div class="rsu-session-chips">
              <span class="rsu-chip"><i class="rsu-dot ${snap ? (feedFresh ? 'ok' : 'bad') : ''}"></i>NY4 Pilot: <strong>${snap ? (feedFresh ? 'Fresh' : 'Stale') : 'Standby'}</strong>${openSlots !== null ? ` (${openSlots}/2 slots)` : ''}</span>
              <span class="rsu-chip"><i class="rsu-dot ${annOk ? 'ok' : ''}"></i>Announcements: <strong>${esc(state.announceHealth?.status || 'Standby')}</strong></span>
              <span class="rsu-chip">Price Stops: <strong>None (0)</strong></span>
              <span class="rsu-chip">SPX 0DTE Protected: <strong>Zero Polling</strong></span>
            </div>
          </div>
        </div>
        ${runs.length ? `<div class="rsu-scope-bar">
          <label>Selected Strategy Scope
            <select data-rsu-control="runId">${runs.map(r => `<option value="${esc(r.id)}"${r.id === curRun?.id ? ' selected' : ''}>${esc(r.label)}</option>`).join('')}</select>
          </label>
          <label>Benchmark Comparison
            <select data-rsu-control="refId">${runs.map(r => `<option value="${esc(r.id)}"${r.id === refRun?.id ? ' selected' : ''}>${esc(r.label)}</option>`).join('')}</select>
          </label>
          <div>
            <span style="display:block;font-size:11px;color:var(--text-secondary,#8aa0bd);margin-bottom:5px">Cost Assumptions</span>
            <div class="rsu-toggle" role="group" aria-label="Cost assumptions">
              <button type="button" data-rsu-cost="stress" aria-pressed="${state.cost === 'stress'}">Stressed (150% APR)</button>
              <button type="button" data-rsu-cost="base" aria-pressed="${state.cost === 'base'}">Base (50% APR)</button>
            </div>
          </div>
        </div>
        <p style="margin:10px 0 0;font-size:12.5px">${esc(curRun?.role_note || '')}</p>` : ''}
        <details style="margin-top:12px;padding-top:10px">
          <summary style="font-size:12px;color:var(--text-secondary,#8aa0bd)">Gate &amp; Skip Reason Reference (Rule Fired vs Fail-Closed Data Gap)</summary>
          <div class="rss-scroll" style="margin:10px 0 0;max-height:260px">
            <table><thead><tr><th>Code</th><th>Class</th><th>Meaning</th></tr></thead><tbody>
              ${(state.doc?.reason_taxonomy || []).map(r => `<tr><td><code>${esc(r.code)}</code></td><td><span class="rsu-badge ${esc(r.tier)}">${esc(r.tier === 'data_gap' ? 'DATA / CONTAINMENT' : r.tier === 'entered' ? 'ENTERED' : 'RULE FIRED')}</span></td><td style="white-space:normal;text-align:left">${esc(r.meaning)}</td></tr>`).join('')}
            </tbody></table>
          </div>
        </details>
      </div>`;
    }

    function navHtml() {
      return `<nav class="rsu-tabs" aria-label="Reverse-split strategy views">
        ${sections.map(([id, label]) => `<button type="button" class="rsu-tab" data-rss-section="${id}" aria-pressed="${state.tab === id}">${esc(label)}</button>`).join('')}
      </nav>`;
    }

    function renderOverview(doc, run, refRun) {
      const s = run.summary;
      const isStress = state.cost === 'stress';
      const netPnl = isStress ? s.stress_pnl_usd : s.base_pnl_usd;
      const netRet = isStress ? s.stress_ret_on_sold_pct : s.base_ret_on_sold_pct;
      const maxDd = isStress ? s.stress_dd_usd : s.base_dd_usd;
      const fric = isStress ? s.friction_stress_usd : s.friction_base_usd;
      const bor = isStress ? s.borrow_stress_usd : s.borrow_base_usd;

      const btTrail = run.trailing[state.cost] || {};
      const liveTrail = computeLiveTrailingWindows(state.pilotHistory?.sessions || []);
      const monthsRows = run.monthly[state.cost] || [];
      const liveSessions = (state.pilotHistory?.sessions || []).slice(0, 15);

      return `<div class="rsu-cards">
        <div class="rsu-card"><div class="k">${isStress ? 'Stressed' : 'Base'} Net P&amp;L</div><div class="v ${tone(netPnl)}">${smoney(netPnl, 0)}</div><div class="s">${pct100(netRet, 2)} on ${money(s.sold_usd, 0)} sold</div></div>
        <div class="rsu-card"><div class="k">Closing Max Drawdown</div><div class="v rss-negative">${money(maxDd, 0)}</div><div class="s">Worst trade ${money(s.worst_trade_usd, 0)}</div></div>
        <div class="rsu-card"><div class="k">Closed / Open</div><div class="v">${num(s.closed)} / ${num(s.open)}</div><div class="s">${num(s.issuers)} distinct issuers</div></div>
        <div class="rsu-card"><div class="k">Win Rate</div><div class="v">${pct100(s.win_rate_pct, 1)}</div><div class="s">Avg ${num(s.avg_positions, 2)} concurrent (${num(s.days_ge_5)}d &ge;5)</div></div>
        <div class="rsu-card"><div class="k">Median Sale Size</div><div class="v">${money(s.median_sale_usd, 0)}</div><div class="s">${money(run.ticket_cap_usd, 0)} ticket ceiling</div></div>
        <div class="rsu-card"><div class="k">Gross Trading P&amp;L</div><div class="v ${tone(s.gross_usd)}">${smoney(s.gross_usd, 0)}</div><div class="s">Before friction &amp; borrow</div></div>
        <div class="rsu-card"><div class="k">Friction + Borrow Drag</div><div class="v rss-negative">${money(-(fric + bor), 0)}</div><div class="s">Friction ${money(-fric, 0)} · Loan ${money(-bor, 0)}</div></div>
      </div>

      <div class="rsu-panel">
        <h3>Rolling Trailing Windows (5 to 252 Sessions) — Shared Backtest &amp; Live Definition</h3>
        <p style="margin:4px 0 10px;font-size:12px">Computed by one shared definition: partial live track records render <strong>once</strong> at the shortest incomplete window (never duplicated across wider headings), and percentage returns on sold proceeds keep $1,500 backtest caps comparable to $10,000 live caps. Annualized Sharpe is intentionally omitted on lumpy event books.</p>
        <div class="rss-scroll" style="margin:0">
          <table>
            <thead><tr><th>Window</th><th>Backtest Span</th><th>Backtest Trades</th><th>Backtest ${isStress ? 'Stress' : 'Base'} P&amp;L</th><th>Backtest P&amp;L / Sold</th><th>Backtest Window DD</th><th>Live NY4 P&amp;L</th><th>Live Coverage</th></tr></thead>
            <tbody>
              ${WINDOWS.map(w => {
                const bw = btTrail[String(w)] || {};
                const lw = liveTrail[String(w)] || {};
                const liveCell = lw.status === 'complete'
                  ? `<span class="${tone(lw.pnl_usd)}">${smoney(lw.pnl_usd, 2)}</span>${lw.return_on_sold_pct != null ? ` (${pct100(lw.return_on_sold_pct, 1)})` : ''}`
                  : lw.status === 'partial'
                    ? `<span class="rsu-badge partial">PARTIAL</span> ${smoney(lw.pnl_usd, 2)}`
                    : '—';
                const covPct = Math.min(100, Math.round(((lw.available_sessions || 0) / w) * 100));
                const covCell = lw.status === 'unavailable'
                  ? 'Sign in / awaiting pilot'
                  : lw.status === 'complete'
                    ? `${w} / ${w} reconciled`
                    : `<span class="rsu-cov-bar"><i style="width:${covPct}%"></i></span>${lw.available_sessions} / ${w} (needs ${lw.needed_more} more)`;
                return `<tr>
                  <td><strong>${w} sessions</strong></td>
                  <td>${esc(bw.start_day ? `${bw.start_day} → ${bw.end_day}` : '—')}</td>
                  <td>${num(bw.closed_trades)}</td>
                  <td class="${tone(bw.marked_pnl_usd)}">${smoney(bw.marked_pnl_usd, 0)}</td>
                  <td class="${tone(bw.return_on_sold_pct)}">${bw.return_on_sold_pct != null ? pct100(bw.return_on_sold_pct, 2) : '—'}</td>
                  <td class="rss-negative">${money(bw.max_dd_in_window_usd, 0)}</td>
                  <td>${liveCell}</td>
                  <td>${covCell}</td>
                </tr>`;
              }).join('')}
            </tbody>
          </table>
        </div>
      </div>

      <div class="rsu-grid-2">
        <div class="rsu-panel">${dualChartSvg(run, refRun, state.cost)}</div>
        <div class="rsu-panel">${chart(run.daily, state.cost === 'stress' ? 'stress_dd' : 'base_dd', `Underwater Closing Drawdown (${state.cost === 'stress' ? 'Stressed' : 'Base'})`)}</div>
      </div>

      <div class="rsu-panel">
        <h3>Calendar-Month ${isStress ? 'Stressed' : 'Base'} Net P&amp;L (${esc(run.label)})</h3>
        <div class="rss-scroll" style="margin:0">
          <table class="rsu-month-sheet">
            <thead><tr><th>Year</th>${MONTHS.map(m => `<th>${m}</th>`).join('')}<th>YTD</th></tr></thead>
            <tbody>
              ${monthsRows.map(r => `<tr>
                <td><strong>${esc(r.year)}</strong></td>
                ${r.months.map(v => v === null ? '<td style="opacity:.45">—</td>' : `<td class="${v > 0 ? 'rsu-mpos' : v < 0 ? 'rsu-mneg' : ''}">${smoney(v, 0)}</td>`).join('')}
                <td class="rsu-ytd ${tone(r.ytd)}">${smoney(r.ytd, 0)}</td>
              </tr>`).join('')}
            </tbody>
          </table>
        </div>
      </div>

      <div class="rsu-panel">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap">
          <h3 style="margin:0">Signal &amp; Gate Parity — Recent NY4 Post-Close Sessions</h3>
          <button type="button" data-rss-section="execution">Open Live NY4 Execution Detail →</button>
        </div>
        ${liveSessions.length ? `<div class="rss-scroll" style="margin:10px 0 0">
          <table>
            <thead><tr><th>Session (ET)</th><th>State</th><th>Armed</th><th>Notices</th><th>Passed</th><th>Blocked</th><th>Sources Behind</th><th>Orders / Fills</th><th>Symbol</th><th>Live P&amp;L</th></tr></thead>
            <tbody>
              ${liveSessions.map(r => {
                const lag = (r.sourcesBehind || 0) > 0 || ['invalid', 'missing', 'unreconciled', 'overdue'].includes(r.state);
                return `<tr>
                  <td><strong>${esc(r.day)}</strong></td>
                  <td><span class="rsu-badge ${lag ? 'data_gap' : r.state === 'closed' ? 'live' : 'rule_fired'}">${esc(words(r.state))}</span></td>
                  <td>${r.armed == null ? '—' : r.armed ? 'Yes' : 'No'}</td>
                  <td>${num(r.notices)}</td>
                  <td>${num(r.passed)}</td>
                  <td>${num(r.blocked)}</td>
                  <td>${(r.sourcesBehind || 0) > 0 ? `<span class="rsu-badge warn">${num(r.sourcesBehind)} BEHIND</span>` : '0'}</td>
                  <td>${num(r.orders)} / ${num(r.fills)}</td>
                  <td>${esc(r.symbol || '—')}</td>
                  <td class="${tone(r.pnl)}">${finite(r.pnl) ? smoney(r.pnl, 2) : '—'}</td>
                </tr>`;
              }).join('')}
            </tbody>
          </table>
        </div>` : `<p style="margin:8px 0 0;font-size:12.5px">Sign in through Cloudflare Access to load dated NY4 post-close parity reports alongside the historical simulation.</p>`}
      </div>`;
    }

    function renderMethodAndParameters(doc) {
      const layers = [
        ['all', 'All System Layers'],
        ['freeze', '1. Pre-09:25 Freeze'],
        ['entry', '2. NY4 Client 60 Entry'],
        ['borrow', '3. T+1 Borrow & Hold'],
        ['cover', '4. Session 5 Cover'],
        ['shield', '5. SPX 0DTE Shields'],
      ];
      return `<div class="rsu-panel">
        <h3>How One Trade Works End-to-End (Interactive Architecture &amp; Lifecycle Map)</h3>
        <p style="margin:4px 0 8px;font-size:12.5px">Select a stage below to isolate how public disclosures, pre-open borrow checks, bounded NY4 Client 60 tickets, and post-close IBKR Flex reconciliation fit together without ever polling IB Gateway.</p>
        <div class="rsu-pipe-filters" role="group" aria-label="Highlight lifecycle stage">
          ${layers.map(([id, label]) => `<button type="button" data-rsu-pipe="${id}" aria-pressed="${state.pipeLayer === id}">${esc(label)}</button>`).join('')}
        </div>
        ${pipelineDiagramSvg(state.pipeLayer)}
      </div>

      <div class="rsu-panel">
        <h3>Sleeve Guide — Installed Live NY4 Policy vs Paper Candidate v2 vs Falsified Sleeves</h3>
        <div class="rsu-sleeve-grid">
          ${(doc.sleeves || []).map(sl => `<div class="rsu-sleeve-box">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px">
              <strong>${esc(sl.label)}</strong>
              <span class="rsu-badge ${esc(sl.status_tone)}">${esc(sl.status)}</span>
            </div>
            <div style="font-size:12px;color:var(--text-secondary,#afbdcf)"><strong>Trigger:</strong> ${esc(sl.trigger)}</div>
            <div style="font-size:12px;color:var(--text-secondary,#afbdcf);margin-top:4px"><strong>Clock &amp; Hold:</strong> ${esc(sl.clock)} · <strong>${esc(sl.hold)}</strong></div>
            <div style="font-size:11.5px;color:var(--text-muted,#91a1b5);margin-top:4px"><strong>Sizing &amp; Risk:</strong> ${esc(sl.sizing)}</div>
          </div>`).join('')}
        </div>
      </div>

      <div class="rsu-panel">
        <h3>Parameter Provenance Ledger — Why &amp; How Every Parameter Was Derived</h3>
        <p style="margin:4px 0 10px;font-size:12.5px">Click any parameter row to inspect the exact counterfactual ablation table and historical failure cases (<code>JAGX</code>, <code>AREB</code>, <code>DBGI</code>, <code>UOKA</code>, <code>TPH</code>, <code>WW</code>) that established it.</p>
        <div class="rss-scroll" style="margin:0;max-height:none">
          <table>
            <thead><tr><th>Parameter</th><th>Installed Live NY4</th><th>Paper Candidate v2</th><th>Empirical Proof Summary</th></tr></thead>
            <tbody>
              ${(doc.parameter_provenance || []).map(p => {
                const open = state.expandedParam === p.id;
                return `<tr class="rsu-param-row" data-rsu-param="${esc(p.id)}" aria-expanded="${open}" tabindex="0">
                  <td><strong>${open ? '▾ ' : '▸ '}${esc(p.parameter)}</strong></td>
                  <td style="white-space:normal;max-width:210px;text-align:left">${esc(p.live_ny4)}</td>
                  <td style="white-space:normal;max-width:230px;text-align:left">${esc(p.paper_v2)}</td>
                  <td class="rss-positive" style="white-space:normal;max-width:280px;text-align:left"><strong>${esc(p.headline_impact)}</strong></td>
                </tr>
                ${open ? `<tr class="rsu-param-detail"><td colspan="4">
                  <div style="margin-bottom:8px"><strong>Operational Rule:</strong> ${esc(p.plain_rule)}</div>
                  <div style="margin-bottom:10px;color:var(--text-secondary,#afbdcf)"><strong>Why / How Derived:</strong> ${esc(p.why_derived)}</div>
                  <ul style="margin:0 0 12px 18px;font-size:12px;color:var(--text-secondary,#afbdcf)">
                    ${(p.case_studies || []).map(cs => `<li>${esc(cs)}</li>`).join('')}
                  </ul>
                  <div class="rss-scroll" style="margin:0">
                    <table>
                      <thead><tr>${(p.ablation_columns || []).map(c => `<th>${esc(c)}</th>`).join('')}</tr></thead>
                      <tbody>
                        ${(p.ablation_rows || []).map(r => `<tr>${r.map((cell, idx) => `<td style="${idx === 0 ? 'text-align:left;font-weight:600' : ''}">${esc(cell)}</td>`).join('')}</tr>`).join('')}
                      </tbody>
                    </table>
                  </div>
                </td></tr>` : ''}`;
              }).join('')}
            </tbody>
          </table>
        </div>
      </div>`;
    }

    function renderExecutionAndBorrow(doc) {
      const ex = doc.execution_calibration || {};
      const bc = doc.borrow_calibration || {};
      const bridge = bc.oct_dec_2026_live_bridge || {};
      const gen = bc.prospective_20270104_genesis || {};

      return `<div class="rsu-panel">
        <h3>1-Second Opening Microstructure &amp; Attainable Entry Size Calibration (359 Split Candidates)</h3>
        <p style="margin:4px 0 10px;font-size:12.5px">Across 359 repeat and middle-band splits ($1,500 request), only <strong>${pct(ex.hour1_share_in_first_60s)}</strong> (median) of first-hour volume prints in seconds 2–59 vs <strong>${pct(ex.hour1_share_in_min_2_to_30)}</strong> in minutes 2–30. Requiring <strong>&ge;1 share filled in seconds 2–59</strong> before working a 15-minute <code>0.96×</code> limit peg raises median fill 4.9×–5.5× while rejecting dead-open delisting traps (<code>DBGI</code>, <code>UOKA</code>).</p>
        <div class="rss-scroll" style="margin:0">
          <table>
            <thead><tr><th>Execution Window ($1,500 Request)</th><th>Filled / 359</th><th>Full $1,500 Fills</th><th>&ge;$750 Fills</th><th>Median Sale</th><th>Total Deployed</th><th>Median Fill vs Open</th></tr></thead>
            <tbody>
              ${(ex.windows || []).map(w => `<tr>
                <td><code>${esc(w.window)}</code></td>
                <td>${num(w.filled_count)} / ${num(w.candidates)}</td>
                <td>${num(w.full_target_fills)}</td>
                <td>${num(w.fills_ge_750_usd)} (${pct(w.pct_fills_ge_750)})</td>
                <td class="rss-positive"><strong>${money(w.median_sale_usd, 0)}</strong></td>
                <td>${money(w.total_deployed_usd, 0)}</td>
                <td>${esc(w.median_fill_px_vs_open_pct.toFixed(2))}%</td>
              </tr>`).join('')}
            </tbody>
          </table>
        </div>
      </div>

      <div class="rsu-grid-2">
        <div class="rsu-panel">
          <h3>Borrow Accounting &amp; Contemporaneous IBKR Supply Bridge</h3>
          <ul style="margin:0 0 12px 18px;font-size:12.5px;color:var(--text-secondary,#afbdcf)">
            <li><strong>IBKR Flex Validation:</strong> Verified <code>${esc(bc.collateral_formula)}</code> across <strong>${num(bc.flex_validated_rows)}</strong> real USD loan rows (<code>$0.00</code> p95 error; single upstream lender root <code>IBKR</code>).</li>
            <li><strong>Security-ID Mapping:</strong> <strong>${num(bc.verified_conid_or_cusip_signals)} / ${num(bc.total_signals)}</strong> candidate signals mapped to verified <code>CONID</code> / <code>CUSIP</code> identifiers.</li>
            <li><strong>Oct–Dec 2026 Contemporaneous Bridge (${num(bridge.contemporaneous_ibkr_snapshots)} daily full-market snapshots, ${num(bridge.tracked_candidates)} candidates):</strong> <strong>${pct(bridge.overall_listed_in_ibkr_ftp_pct)}</strong> listed on IBKR <code>usa.txt</code>, <strong>${pct(bridge.overall_positive_supply_pct)}</strong> with positive pre-open shares, and <strong>${pct(bridge.completed_executable_mean_net_return)}</strong> mean realized net return on the ${num(bridge.completed_executable_count)} completed executable trades (&le;100% APR &amp; full share supply).</li>
          </ul>
          <div style="font-size:12px;border-top:1px solid var(--rss-line,#243245);padding-top:10px">
            <strong>Locked Pre-Open Genesis (${esc(gen.protocol_id)}):</strong> Snapshot <code>${esc(gen.latest_snapshot)}</code> (${num(gen.universe_symbols)} symbols) · ${num(gen.evaluated_count)} pre-open 2027-01-04 candidates evaluated (${num(gen.accepted_count)} accepted, ${num(gen.rejected_count)} rejected &amp; tracked) · SHA-256 <code>${esc((gen.protocol_sha256 || '').slice(0, 16))}…</code>
          </div>
        </div>

        <div class="rsu-panel">
          <h3>Monte Carlo Locate-Rejection Stress (1,000 Draws on Paper v2)</h3>
          <div class="rss-scroll" style="margin:0">
            <table>
              <thead><tr><th>Locate Regime</th><th>Exp. Trades</th><th>Exp. Base</th><th>Exp. Stress</th><th>5th–95th Stress</th><th>P(&gt;$0)</th></tr></thead>
              <tbody>
                ${(bc.monte_carlo_haircuts || []).map(m => `<tr>
                  <td><code>${esc(m.locate_regime)}</code></td>
                  <td>${num(m.expected_trades, 1)}</td>
                  <td class="${tone(m.expected_base_pnl)}">${smoney(m.expected_base_pnl, 0)}</td>
                  <td class="${tone(m.expected_stress_pnl)}"><strong>${smoney(m.expected_stress_pnl, 0)}</strong></td>
                  <td>${smoney(m.p05_stress_pnl, 0)} to ${smoney(m.p95_stress_pnl, 0)}</td>
                  <td class="rss-positive">${pct(m.prob_positive_stress_pnl)}</td>
                </tr>`).join('')}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div class="rsu-panel">
        <details ${state.drawer === 'ny4_live' ? 'open' : ''} data-rsu-drawer="ny4_live">
          <summary style="font-size:14px;font-weight:650">Live NY4 Program &amp; Paper Session Telemetry (Production vs Paper Separated)</summary>
          <div data-rsu-mount="execution" style="margin-top:14px">${global.ReverseSplitExecutionViz ? global.ReverseSplitExecutionViz.render() : '<p>Live execution viewer unavailable.</p>'}</div>
        </details>
      </div>`;
    }

    function renderTradeAuditCard(t) {
      if (!t) return '';
      return `<article class="rss-trade-detail" data-rss-detail tabindex="-1">
        <header>
          <div>
            <p class="rss-kicker">Zero-Plug Trade Audit · ${esc(t.key)}</p>
            <h3>${esc(t.symbol)} <span>· ${esc(t.kind)} · CIK ${esc(t.cik)}</span></h3>
          </div>
          <button type="button" data-rss-close-trade>Close trade detail</button>
        </header>
        <div class="rss-trade-clock">
          <div><small>Short Entry</small><strong>${esc(t.entry)} · ${t.first_sec >= 0 ? `09:30:${String(Math.min(59, t.first_sec)).padStart(2, '0')} (sec ${t.first_sec}..${t.last_sec})` : 'Open proxy'}</strong></div>
          <div><small>Scheduled Cover</small><strong>${esc(t.scheduled)}</strong></div>
          <div><small>Actual Exit &amp; Trigger</small><strong>${esc(t.exit || 'OPEN')} (${esc(t.trigger || 'open')})</strong></div>
          <div><small>Prior APR / Supply</small><strong>${t.apr == null ? 'Modeled (50%/150%)' : pct(t.apr)} · ${t.inventory == null ? 'Unpolled' : num(t.inventory) + ' sh'}</strong></div>
        </div>
        <dl class="rss-detail-metrics">
          <div><dt>Sale Proceeds (${num(t.shares)} sh @ ${price(t.price)})</dt><dd>${money(t.sold, 2)}</dd><small>Requested ${money(t.requested, 0)}${t.partial_entry ? ' · partial fill' : ' · full fill'}</small></div>
          <div><dt>Cover Cost + Open Liability</dt><dd>${money(t.cover_cost + t.open_liability, 2)}</dd><small>Delay ${num(t.delay)}d · ${num(t.restricted_shares)} SSR/unk sh</small></div>
          <div><dt>Gross Trading P&amp;L</dt><dd class="${tone(t.gross)}">${smoney(t.gross, 2)}</dd><small>Peak adverse ${money(t.peak_loss, 2)} · gap ${money(t.worst_gap, 2)}</small></div>
          <div><dt>Stressed Friction (incl. ${money(t.commissions, 2)} comm)</dt><dd class="rss-negative">${money(-t.friction_stress, 2)}</dd><small>Base friction ${money(-t.friction_base, 2)}</small></div>
          <div><dt>Stressed Borrow (${num(t.observed_days)} obs / ${num(t.modeled_days)} mod d)</dt><dd class="rss-negative">${money(-t.borrow_stress, 2)}</dd><small>Base borrow ${money(-t.borrow_base, 2)}</small></div>
          <div><dt>Reconciled Stressed Net P&amp;L</dt><dd class="${tone(t.stress)}"><strong>${smoney(t.stress, 2)} (${pct100(t.stress_ret_pct, 2)})</strong></dd><small>Base net ${smoney(t.base, 2)} · Residual ${money(t.residual_check, 4)}</small></div>
        </dl>
      </article>`;
    }

    function renderDrilldown(doc, run) {
      const q = state.query.trim().toLowerCase();
      const pnlField = state.cost === 'stress' ? 'stress' : 'base';
      let rows = (run.trades || []).filter(t =>
        (!q || `${t.symbol} ${t.cik} ${t.kind} ${t.key}`.toLowerCase().includes(q)) &&
        (!state.sleeveFilter || t.kind === state.sleeveFilter) &&
        (!state.yearFilter || t.entry.startsWith(state.yearFilter)) &&
        (!state.outcomeFilter ||
          (state.outcomeFilter === 'winner' && t[pnlField] > 0) ||
          (state.outcomeFilter === 'loser' && t[pnlField] <= 0) ||
          (state.outcomeFilter === 'emergency' && t.trigger === 'emergency_fee') ||
          (state.outcomeFilter === 'delayed' && t.delay > 0))
      );
      rows = rows.slice().sort((a, b) =>
        state.sort === 'worst' ? a[pnlField] - b[pnlField]
          : state.sort === 'best' ? b[pnlField] - a[pnlField]
          : a.entry.localeCompare(b.entry) || a.symbol.localeCompare(b.symbol)
      );
      const years = [...new Set((run.trades || []).map(t => t.entry.slice(0, 4)))].sort();
      const kinds = [...new Set((run.trades || []).map(t => t.kind))].sort();
      const selectedObj = (run.trades || []).find(t => t.key === state.selectedTrade);
      const taxByCode = Object.fromEntries((doc.reason_taxonomy || []).map(r => [r.code, r]));

      const priDownloads = [
        ['comparisons', 'Scenarios (28)'], ['years', 'Annual'], ['daily', 'Daily'], ['trades', 'Trades'],
        ['decisions', 'Decisions'], ['covers', 'Covers'], ['loans', 'Borrow'],
        ['p1_security_borrow_ledger', 'P1 Security & Borrow'], ['p1_monte_carlo_locate_stress', 'P1 Locate Stress'],
        ['p2_intraday_window_diagnostics', 'P2 Intraday Windows'], ['p34_n4_catalyst_signals', 'P3–P4 Catalysts'],
        ['p34_n4_regime_outcomes', 'P3–P4 Regimes'], ['p5_post_oct12_bridge_candidates', 'P5 Live Bridge'],
        ['p5_preopen_20270104_decisions', 'P5 2027-01-04 Genesis'],
      ];
      const repDownloads = [
        ['comparisons', 'Scenarios (71)'], ['years', 'Annual'], ['daily', 'Daily'], ['trades', 'Trades'],
        ['decisions', 'Decisions'], ['covers', 'Covers'], ['loans', 'Borrow'],
      ];

      return `<div class="rsu-panel">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:10px">
          <h3 style="margin:0">Individual Trade &amp; Session Forensics (${esc(run.label)})</h3>
          <button type="button" data-rsu-export-trades>Export Displayed Trades CSV</button>
        </div>
        <div class="rss-ledger-controls" style="grid-template-columns:1.6fr 1fr 1fr 1fr 1fr">
          <label>Ticker / CIK<input type="search" data-rss-search="query" value="${esc(state.query)}" placeholder="Symbol, CIK or key"></label>
          <label>Sleeve<select data-rsu-control="sleeveFilter"><option value="">All sleeves</option>${kinds.map(k => `<option value="${esc(k)}"${state.sleeveFilter === k ? ' selected' : ''}>${esc(k)}</option>`).join('')}</select></label>
          <label>Year<select data-rsu-control="yearFilter"><option value="">All years</option>${years.map(y => `<option value="${esc(y)}"${state.yearFilter === y ? ' selected' : ''}>${esc(y)}</option>`).join('')}</select></label>
          <label>Outcome<select data-rsu-control="outcomeFilter"><option value="">All trades</option><option value="winner"${state.outcomeFilter === 'winner' ? ' selected' : ''}>Winners</option><option value="loser"${state.outcomeFilter === 'loser' ? ' selected' : ''}>Losers</option><option value="delayed"${state.outcomeFilter === 'delayed' ? ' selected' : ''}>Delayed covers</option><option value="emergency"${state.outcomeFilter === 'emergency' ? ' selected' : ''}>&gt;300% APR exits</option></select></label>
          <label>Sort<select data-rsu-control="sort"><option value="worst"${state.sort === 'worst' ? ' selected' : ''}>Worst ${state.cost} P&amp;L</option><option value="best"${state.sort === 'best' ? ' selected' : ''}>Best ${state.cost} P&amp;L</option><option value="date"${state.sort === 'date' ? ' selected' : ''}>Entry date</option></select></label>
        </div>
        <p style="margin:10px 0;font-size:12px" role="status">${num(rows.length)} of ${num((run.trades || []).length)} trades shown · Matching ${state.cost} net P&amp;L <strong>${smoney(rows.reduce((a, t) => a + t[pnlField], 0), 2)}</strong> (select any ticker for zero-plug audit)</p>
        ${renderTradeAuditCard(selectedObj)}
        <div class="rss-scroll" style="margin:0;max-height:460px">
          <table>
            <thead><tr><th>Ticker</th><th>Sleeve</th><th>Entry → Exit</th><th>Req / Sold</th><th>Shares</th><th>Prior APR</th><th>Gross</th><th>Borrow (${state.cost})</th><th>Friction (${state.cost})</th><th>Net (${state.cost})</th><th>Trigger</th></tr></thead>
            <tbody>
              ${rows.map(t => {
                const netV = t[pnlField];
                const borV = state.cost === 'stress' ? t.borrow_stress : t.borrow_base;
                const friV = state.cost === 'stress' ? t.friction_stress : t.friction_base;
                return `<tr>
                  <td><button type="button" class="rss-trade-link" data-rss-trade="${esc(t.key)}">${esc(t.symbol)}</button></td>
                  <td><code>${esc(t.kind)}</code></td>
                  <td>${esc(t.entry)} → ${esc(t.exit || 'OPEN')}</td>
                  <td>${money(t.requested, 0)} / <strong>${money(t.sold, 2)}</strong></td>
                  <td>${num(t.shares)}</td>
                  <td>${t.apr == null ? '—' : pct(t.apr)}</td>
                  <td class="${tone(t.gross)}">${smoney(t.gross, 2)}</td>
                  <td>${money(-borV, 2)}</td>
                  <td>${money(-friV, 2)}</td>
                  <td class="${tone(netV)}"><strong>${smoney(netV, 2)}</strong></td>
                  <td>${esc(t.trigger || 'open')}</td>
                </tr>`;
              }).join('')}
            </tbody>
          </table>
        </div>
      </div>

      <div class="rsu-panel">
        <h3>Candidate Admission &amp; Rejection Funnel (${num(run.summary.candidates)} Evaluated Signals)</h3>
        <div class="rss-scroll" style="margin:0;max-height:300px">
          <table>
            <thead><tr><th>Decision / Skip Code</th><th>Classification</th><th>Candidates</th><th>Explanation</th></tr></thead>
            <tbody>
              ${Object.entries(run.decision_counts || {}).map(([code, cnt]) => {
                const meta = taxByCode[code] || { tier: 'rule_fired', meaning: words(code) };
                return `<tr>
                  <td><code>${esc(code)}</code></td>
                  <td><span class="rsu-badge ${esc(meta.tier)}">${esc(meta.tier === 'data_gap' ? 'DATA / CONTAINMENT' : meta.tier === 'entered' ? 'ENTERED' : 'RULE FIRED')}</span></td>
                  <td><strong>${num(cnt)}</strong></td>
                  <td style="white-space:normal;text-align:left">${esc(meta.meaning)}</td>
                </tr>`;
              }).join('')}
            </tbody>
          </table>
        </div>
      </div>

      <div class="rsu-panel">
        <h3 style="margin-bottom:6px">Live Feeds &amp; Full Standalone Research Books</h3>
        <details ${state.drawer === 'live_announcements' ? 'open' : ''} data-rsu-drawer="live_announcements">
          <summary>Live Public Announcement Monitor (EDGAR / Press Wires / Distress Scores)</summary>
          <div data-rsu-mount="live" style="margin-top:12px">${global.ReverseSplitLiveViz ? global.ReverseSplitLiveViz.render() : '<p>Announcement monitor unavailable.</p>'}</div>
        </details>
        <details ${state.drawer === 'shadow_tracker' ? 'open' : ''} data-rsu-drawer="shadow_tracker">
          <summary>Prospective Intraday Shadow Collector</summary>
          <div data-rsu-mount="shadow" style="margin-top:12px">${global.ReverseSplitShadowViz ? global.ReverseSplitShadowViz.render() : '<p>Shadow collector unavailable.</p>'}</div>
        </details>
        <details ${state.drawer === 'book_priorities' ? 'open' : ''} data-rsu-drawer="book_priorities">
          <summary>Standalone Book: Priorities 1–5 Full 28-Scenario Explorer &amp; 14 Raw CSV Ledgers</summary>
          <div style="margin:10px 0;display:flex;gap:12px;flex-wrap:wrap;align-items:center">
            <a href="short-priorities/" target="_blank" rel="noopener">Open Priorities 1–5 Full Screen ↗</a>
            <a href="short-priorities/research.html" target="_blank" rel="noopener">Read Walkthrough ↗</a>
            ${priDownloads.map(([f, lbl]) => `<a href="short-priorities/${f}.csv" download>${esc(lbl)} CSV</a>`).join(' · ')}
          </div>
          ${state.drawer === 'book_priorities' ? `<iframe title="Short portfolio Priorities 1-5 explorer" src="short-priorities/" style="display:block;width:100%;height:75vh;min-height:520px;border:1px solid var(--rss-line)"></iframe>` : ''}
        </details>
        <details ${state.drawer === 'book_replay' ? 'open' : ''} data-rsu-drawer="book_replay">
          <summary>Standalone Book: January 2 Opening-Minute Replay (71 Scenarios &amp; 7 Raw CSV Ledgers)</summary>
          <div style="margin:10px 0;display:flex;gap:12px;flex-wrap:wrap;align-items:center">
            <a href="short-replay/" target="_blank" rel="noopener">Open Jan 2 Replay Full Screen ↗</a>
            <a href="short-replay/research" target="_blank" rel="noopener">Read Study Guide ↗</a>
            ${repDownloads.map(([f, lbl]) => `<a href="short-replay/${f}.csv" download>${esc(lbl)} CSV</a>`).join(' · ')}
          </div>
          ${state.drawer === 'book_replay' ? `<iframe title="Short portfolio backtest and trade explorer" src="short-replay/" style="display:block;width:100%;height:75vh;min-height:520px;border:1px solid var(--rss-line)"></iframe>` : ''}
        </details>
      </div>`;
    }

    function mountOpenDrawers() {
      if (state.tab === 'execution') {
        const exDetails = host.querySelector('details[data-rsu-drawer="ny4_live"]');
        const exMount = host.querySelector('[data-rsu-mount="execution"]');
        if (exDetails?.open && exMount && global.ReverseSplitExecutionViz) {
          global.ReverseSplitExecutionViz.attach(exMount);
        }
      }
      if (state.tab === 'drilldown') {
        const lvDetails = host.querySelector('details[data-rsu-drawer="live_announcements"]');
        const lvMount = host.querySelector('[data-rsu-mount="live"]');
        if (lvDetails?.open && lvMount && global.ReverseSplitLiveViz) {
          global.ReverseSplitLiveViz.attach(lvMount);
        }
        const shDetails = host.querySelector('details[data-rsu-drawer="shadow_tracker"]');
        const shMount = host.querySelector('[data-rsu-mount="shadow"]');
        if (shDetails?.open && shMount && global.ReverseSplitShadowViz) {
          global.ReverseSplitShadowViz.attach(shMount);
        }
      }
    }

    function paint() {
      if (!host.isConnected) return;
      disposeSubViews();
      host.removeAttribute('aria-busy');
      host.dataset.rssReady = 'true';

      if (state.docError && !state.doc) {
        host.innerHTML = `${topStripHtml()}${navHtml()}
          <div class="rsu-panel">
            <p role="alert">${esc(state.docError)}</p>
            <button type="button" data-rss-retry>Retry Unified Strategy Data</button>
          </div>`;
        return;
      }
      if (!state.doc) {
        host.innerHTML = `${topStripHtml()}${navHtml()}<p role="status">Loading unified backtest &amp; parameter provenance…</p>`;
        return;
      }

      const runs = state.doc.runs || [];
      const curRun = runs.find(r => r.id === state.runId) || runs[0];
      const refRun = runs.find(r => r.id === state.refId) || runs[1] || runs[0];
      host.dataset.scenario = curRun.id;

      const body = state.tab === 'method'
        ? renderMethodAndParameters(state.doc)
        : state.tab === 'execution'
          ? renderExecutionAndBorrow(state.doc)
          : state.tab === 'drilldown'
            ? renderDrilldown(state.doc, curRun)
            : renderOverview(state.doc, curRun, refRun);

      host.innerHTML = `${topStripHtml()}${navHtml()}<div data-rss-body>${body}</div>
        <footer class="rss-footer">reverse_split_unified.v1 · ${esc(curRun.id)} · Data through ${esc(state.doc.calendar_range?.end)} + Oct–Dec 2026 live borrow bridge · Research &amp; read-only live status (zero Gateway connections or order authority)</footer>`;
      mountOpenDrawers();
    }

    async function loadAll() {
      if (typeof fetch !== 'function') return;
      host.setAttribute('aria-busy', 'true');
      const tasks = [
        loadUnifiedData().then(d => { state.doc = d; state.docError = ''; }).catch(e => { state.docError = e.message; }),
        fetch(PILOT_API + '?history=1', { cache: 'no-store' })
          .then(r => r.ok ? r.json() : null)
          .then(d => { if (d?.mode === 'live_history') state.pilotHistory = d; })
          .catch(() => {}),
        fetch(PILOT_API, { cache: 'no-store' })
          .then(r => r.ok ? r.json() : null)
          .then(d => { if (d && typeof d === 'object' && d.feed) state.pilotLive = d; })
          .catch(() => {}),
        fetch(ANNOUNCE_HEALTH_API, { cache: 'no-store' })
          .then(r => r.ok ? r.json() : null)
          .then(d => { if (d && typeof d === 'object') state.announceHealth = d; })
          .catch(() => {}),
      ];
      await Promise.allSettled(tasks);
      paint();
    }

    const controller = {
      setSection(rawSection) {
        const mapped = mapRouteSection(rawSection);
        if (mapped.tab !== state.tab || mapped.drawer !== state.drawer) {
          state.tab = mapped.tab;
          state.drawer = mapped.drawer;
          paint();
        }
      },
    };
    controllers.set(host, controller);

    host.addEventListener('change', e => {
      const key = e.target.dataset.rsuControl;
      if (!key) return;
      state[key] = e.target.value;
      paint();
    });

    host.addEventListener('input', e => {
      const key = e.target.dataset.rssSearch;
      if (!key) return;
      const pos = e.target.selectionStart;
      state[key] = e.target.value;
      paint();
      const next = host.querySelector(`[data-rss-search="${key}"]`);
      next?.focus();
      next?.setSelectionRange(pos, pos);
    });

    host.addEventListener('toggle', e => {
      const dr = e.target?.dataset?.rsuDrawer;
      if (!dr) return;
      if (e.target.open) {
        state.drawer = dr;
        if (dr === 'book_priorities' || dr === 'book_replay') paint();
        else mountOpenDrawers();
      } else if (state.drawer === dr) {
        state.drawer = '';
      }
    }, true);

    host.addEventListener('click', e => {
      const paramRow = e.target.closest('[data-rsu-param]');
      if (paramRow) {
        const pid = paramRow.dataset.rsuParam;
        state.expandedParam = state.expandedParam === pid ? '' : pid;
        paint();
        return;
      }
      const btn = e.target.closest('button');
      if (!btn) return;
      if (btn.dataset.rssSection) {
        const mapped = mapRouteSection(btn.dataset.rssSection);
        state.tab = mapped.tab;
        state.drawer = mapped.drawer;
        paint();
        options.onSectionChange?.(state.tab);
      } else if (btn.dataset.rsuCost) {
        state.cost = btn.dataset.rsuCost;
        paint();
      } else if (btn.dataset.rsuPipe) {
        state.pipeLayer = btn.dataset.rsuPipe;
        paint();
      } else if (btn.dataset.rssTrade) {
        state.selectedTrade = btn.dataset.rssTrade;
        paint();
        host.querySelector('[data-rss-detail]')?.focus();
      } else if (btn.hasAttribute('data-rss-close-trade')) {
        state.selectedTrade = '';
        paint();
      } else if (btn.hasAttribute('data-rss-retry')) {
        unifiedCache = null;
        loadAll();
      } else if (btn.hasAttribute('data-rsu-export-trades') && state.doc) {
        const run = (state.doc.runs || []).find(r => r.id === state.runId) || state.doc.runs[0];
        const blob = new Blob([csv(run.trades || [])], { type: 'text/csv;charset=utf-8' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `${run.id}-trades.csv`;
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      }
    });

    paint();
    await loadAll();
  }

  function setSection(container, section) {
    const host = container.matches?.('[data-reverse-split-strategy]') ? container : container.querySelector?.('[data-reverse-split-strategy]');
    controllers.get(host)?.setSection(section);
  }

  const api = {
    render,
    attach,
    setSection,
    checked,
    esc,
    csv,
    chart,
    formatMetric,
    sections,
    mapRouteSection,
    computeLiveTrailingWindows,
  };
  global.ReverseSplitStrategyViz = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window === 'undefined' ? globalThis : window);
