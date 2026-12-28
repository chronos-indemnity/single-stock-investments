'use strict';
// The valuation cell on the Portfolio page. Every company, model and position here is invented.
const assert = require('node:assert/strict');
const test = require('node:test');
const fs = require('node:fs');
const path = require('node:path');
const harness = import('../../../dashboard/cloudflare/spa-harness.mjs');

const DASHBOARD = path.join(__dirname, '../../../dashboard');
const NOW = Date.parse('2027-03-10T18:00:00Z');
const BASE = ['ui-format.js', 'research-data.js', 'portfolio-viz.js'];
const DESK = ['ui-format.js', 'valuation-viz.js', 'research-data.js', 'darwin-cc-viz.js', 'portfolio-viz.js', 'compounders.js', 'compounder-desk.js', 'compounder-desk-view.js'];
const POLICY = {
  hurdles: { start_pct: 11, full_pct: 14 }, sizes: [{ return_pct: 11, size_pct: 1 }],
  sell_review: { price_to_value: 3, value_return_pct: 9 }, models: { max_age_days: 150, max_price_age_days: 6 },
};
const flat = (growth, exit_multiple) => ({ growth, payout: 30, buyback: 60, exit_multiple, reinvest: 10 });
const MODEL = {
  ticker: 'NEWX', status: 'draft', made_on: '2027-02-01', currency: 'USD', price_currency: 'USD', fx: 1,
  report: { period: '2026-12-31', filed: '2027-01-29' }, shares_m: 100, cash_ps: 5, net_cash_ps: 0,
  cases: { bear: flat(3, 13), base: flat(9, 20), bull: flat(12, 24) },
};
const range = (base) => ({ low: base - 1, base, high: base + 1 });
/** A company row with a live forecast: worth 125 a share, 9.5% a year. */
const covered = (ticker, currency = 'USD') => ({
  ticker, quote_ticker: ticker, units: { currency },
  valuation_decision: {
    calculation_status: 'available', research_return_available: true, forecast_id: 'f1', quote_currency: currency, price_per_share: 100,
    value_per_share: range(125), forward_return_at_price_pct: range(9.5), dates: { price_as_of: '2027-03-09', model_as_of: '2027-02-01' },
    market_sync: { status: 'verified', valid_until: '2027-03-11T00:00:00Z' },
  },
});
const formula = { tier: 'first_pass_screen', label: '1st-pass screen', as_of: '2027-01-15', pv: range(70), irr_pct: range(4), currency: 'USD' };
const deskFile = (model, ticker = 'NEWX') => ({ schema: 'compounder-desk/1', policy: POLICY, models: { [ticker]: { ...model, ticker } } });
const READ = { read_on: '2027-03-09', newest_report: { period: '2026-12-31', filed: '2027-01-29' } };

/** Opens the page holding `symbol` and waits until everything has loaded. `drew` is how many shares Drew holds, whoever's book is shown. */
async function open({ symbol = 'NEWX', currency = 'USD', data = null, desk = { __status: 403 }, index = {}, scripts = BASE, scope = 'all', shares = 10, drew = shares, measures, prepare } = {}) {
  const { FakeClock, loadScripts, settle } = await harness;
  const book = (quantity) => ({
    status: 'complete', snapshot: { base_currency: 'USD', session_date: '2027-03-09' }, account_values: [], allocation_status: 'complete',
    positions: [symbol, 'ZZZ'].map((name, i) => ({ symbol: name, local_symbol: name, sec_type: 'STK', conid: i, mark_decimal: '100', currency: i ? 'USD' : currency,
      quantity_decimal: String(i ? 1 : quantity), market_value_decimal: String(i ? 100 : quantity * 100), allocations: [{ owner: 'any', strategy: 'core', quantity_decimal: String(i ? 1 : quantity) }] }))
      .filter((row) => row.quantity_decimal !== '0'),
  });
  const page = loadScripts(scripts, {
    clock: new FakeClock(NOW),
    routes: (url) => url.startsWith('/api/v2/portfolio/book') ? book(url.endsWith('owner=drew') ? drew : shares)
      : url === '/api/compounder-desk' ? desk
      : url === 'data/compounder_measures.json' ? measures || { companies: { NEWX: READ } }
      : {},
  });
  page.window.ResearchData.setCompletedIndex({ companies: index });
  prepare?.(page);
  let current = data;
  const show = async () => { page.window.PortfolioViz.openPortfolio(() => {}, () => current); await settle(); };
  page.window.PortfolioViz.setRoute(scope, 'positions');
  await show();
  return { ...page, settle, text: () => page.element('portfolio-content').innerHTML, replace(next) { current = next; return show(); } };
}

test('the page hands over a reader of its data, because a top-level let is not on window', () => {
  const html = fs.readFileSync(path.join(DASHBOARD, 'index.html'), 'utf8');
  assert.match(html, /PortfolioViz\.openPortfolio\(\(\) => syncRouteHash\(\), \(\) => data\)/);
  for (const file of fs.readdirSync(DASHBOARD).filter((name) => name.endsWith('.js')))
    assert.doesNotMatch(fs.readFileSync(path.join(DASHBOARD, file), 'utf8'), /\bwindow\??\.data\b/, file);
});

test('a covered holding shows the live forecast from the page data, also after that data is replaced', async () => {
  const page = await open({ data: { tickers: [covered('NEWX')] }, index: { NEWX: { models: [formula] } } });
  assert.match(page.text(), /\$125\.00 · 9\.5%/);
  assert.doesNotMatch(page.text(), /Formula only/);
  await page.replace({ tickers: [] });
  assert.match(page.text(), /Formula only/);
});

test('a holding under an old ticker finds the company under its new one', async () => {
  const tickers = [covered('NEWX')];
  const own = await open({ symbol: 'OLDX', data: { tickers, ticker_aliases: { OLDX: 'NEWX' } } });
  assert.match(own.text(), /#\/research\/coverage\/NEWX\?section=valuation">\$125\.00 · 9\.5%/);
  const list = await open({ symbol: 'OLDX', data: { tickers }, prepare: ({ window }) => { window.ResearchList = { resolve: (t) => t === 'OLDX' ? 'NEWX' : t }; } });
  assert.match(list.text(), /\$125\.00 · 9\.5%/);
});

test('in Drew\'s book an owner model comes before the forecast and the formula, with the desk\'s own label', async () => {
  const data = { tickers: [covered('NEWX')], ticker_aliases: { OLDX: 'NEWX' } };
  for (const symbol of ['NEWX', 'OLDX']) {
    const page = await open({ symbol, scope: 'drew', scripts: DESK, data, desk: deskFile(MODEL), index: { NEWX: { models: [formula] } } });
    const { decision } = page.window.CompounderView.row({ ...data.tickers[0], legacy_tickers: ['OLDX'] });
    assert.equal(typeof decision.return_pct, 'number', decision.reason);
    assert.equal(decision.label, 'Hold', 'the desk sees the holding under either name');
    assert.ok(page.text().includes(`title="${decision.reason}">${decision.return_pct.toFixed(1)}% a year · Hold</a>`), symbol);
    assert.match(page.text(), /Owner model · draft · Results to 2026-12-31/);
    assert.doesNotMatch(page.text(), /\$125\.00|Formula only/);
  }
});

test('the desk\'s label follows from what Drew owns, so no other book and no short position shows it', async () => {
  const cheap = deskFile({ ...MODEL, cash_ps: 8 }), data = { tickers: [covered('NEWX')] };
  const cell = async (options) => {
    const page = await open({ scripts: DESK, data, desk: cheap, ...options });
    return page.text().match(/>([\d.]+% a year[^<]*)<\/a><br><span class="ph-dim">Owner model · draft/)?.[1];
  };
  const bare = /^[\d.]+% a year$/;
  for (const scope of ['michael', 'all']) for (const drew of [0, 10]) assert.match(await cell({ scope, drew }), bare, `${scope}, Drew holds ${drew}`);
  for (const scope of ['michael', 'all', 'drew']) assert.match(await cell({ scope, shares: -10 }), bare, `short in ${scope}`);
  assert.match(await cell({ scope: 'drew' }), / · Hold$/);
});

test('an owner model that is out of date shows its results date, its draft mark and why, and no return', async () => {
  const old = { ...MODEL, made_on: '2026-09-01', report: { period: '2026-06-30' } };
  for (const scope of ['drew', 'michael', 'all']) {
    const page = await open({ scope, scripts: DESK, data: { tickers: [covered('NEWX')] }, desk: deskFile(old) });
    assert.match(page.text(), /title="New results to [^"]+">Needs update<\/a><br><span class="ph-dim">Owner model · draft · Results to 2026-06-30</);
    assert.doesNotMatch(page.text(), /% a year|\$125\.00/);
  }
  const review = { ...deskFile(MODEL), reviews: { NEWX: { since: '2027-03-02', reason: '"<b>new chief' } } };
  const page = await open({ scripts: DESK, data: { tickers: [covered('NEWX')] }, desk: review });
  assert.match(page.text(), /title="Under review since Mar 2, 2027: &quot;&lt;b&gt;new chief">Needs update/);
});

test('the same symbol in another currency is not taken for the same company, whatever is on file for it', async () => {
  const page = await open({ currency: 'CAD', scripts: DESK, data: { tickers: [covered('NEWX')] }, desk: deskFile(MODEL), index: { NEWX: { models: [formula] } } });
  assert.ok(page.window.CompounderDesk.desk, 'the model did load');
  assert.match(page.text(), /#\/research\/coverage\/NEWX">Research →/);
  assert.doesNotMatch(page.text(), /Owner model|\$125\.00|Formula only/);
});

test('the broker\'s spelling finds the company, and an exchange suffix only in its own currency', async () => {
  const tickers = [covered('NEW.B'), covered('ABC'), covered('ABC.TO', 'CAD'), covered('XYZ.TO', 'CAD')];
  const cell = async (symbol, currency) => (await open({ symbol, currency, scripts: DESK, data: { tickers } })).text();
  assert.match(await cell('NEW B', 'USD'), /coverage\/NEW\.B\?section=valuation">\$125\.00 · 9\.5%/);
  assert.match(await cell('ABC', 'CAD'), /coverage\/ABC\.TO\?section=valuation">CA\$125\.00 · 9\.5%/, 'past the American company of the same name');
  assert.match(await cell('ABC', 'USD'), /coverage\/ABC\?section=valuation">\$125\.00/);
  assert.match(await cell('XYZ', 'USD'), /coverage\/XYZ">Research →/);
  const model = { ...MODEL, currency: 'CAD', price_currency: 'CAD' };
  const page = await open({ symbol: 'XYZ', currency: 'CAD', scope: 'drew', scripts: DESK, data: { tickers }, desk: deskFile(model, 'XYZ.TO'), measures: { companies: { 'XYZ.TO': READ } } });
  assert.match(page.text(), /coverage\/XYZ\.TO\?section=valuation"[^>]*>[\d.]+% a year · Buy</, 'without an exchange rate the size held is not known');
});

test('a damaged desk file leaves the page working, on the first visit and the next', async () => {
  const file = deskFile(MODEL), data = { tickers: [covered('NEWX')] };
  for (const desk of [{ ...file, rates: { rows: {} } }, { ...file, policy: {} }, { ...file, models: { NEWX: true } }, { ...file, models: { NEWX: { ...MODEL, cases: null } } }]) {
    const page = await open({ scripts: DESK, data, desk });
    for (let visit = 1; visit <= 2; visit++) {
      assert.match(page.text(), /ph-symbol-link[^>]*>(\$125\.00 · 9\.5%|Needs update)</, `visit ${visit}`);
      await page.replace(data);
    }
  }
});

test('a page file that did not load says nothing about the model, so the forecast stays', async () => {
  const data = { tickers: [covered('NEWX')] };
  for (const missing of [{ measures: { __status: 404 } }, { desk: { ...deskFile(MODEL), policy: undefined } }]) {
    const page = await open({ scripts: DESK, data, desk: deskFile(MODEL), ...missing });
    assert.match(page.text(), /\$125\.00 · 9\.5%/);
    assert.doesNotMatch(page.text(), /Needs update/);
  }
  const page = await open({ scripts: DESK, data: null, desk: deskFile(MODEL), index: { NEWX: { models: [formula] } } });
  assert.match(page.text(), /Formula only/, 'the company rows did not load');
});

test('a first visit reads each book once, and a second visit reads only the book on screen', async () => {
  const data = { tickers: [covered('NEWX')] };
  for (const [scope, first, second] of [
    ['drew', ['book?owner=drew', 'book?owner=all', 'sleeves/book?owner=drew'], ['book?owner=drew', 'book?owner=all', 'sleeves/book?owner=drew']],
    ['michael', ['book?owner=michael', 'book?owner=all', 'book?owner=drew', 'sleeves/book?owner=drew'], ['book?owner=michael', 'book?owner=all']],
    ['all', ['book?owner=all', 'book?owner=drew', 'sleeves/book?owner=drew'], ['book?owner=all']],
  ]) {
    const page = await open({ scope, scripts: DESK, data, desk: deskFile(MODEL) });
    const books = (from) => page.fetches.slice(from).filter((url) => /book\?owner/.test(url)).map((url) => url.replace(/^\/api\/v\d\/(portfolio\/)?/, '')).sort();
    assert.deepEqual(books(0), [...first].sort(), scope);
    assert.equal(page.window.CompounderDesk.positions.held.length, 2, 'the desk still has Drew\'s positions');
    const seen = page.fetches.length;
    await page.replace(data);
    assert.deepEqual(books(seen), [...second].sort(), `${scope} again`);
  }
});

test('when the owner models are refused or down, the live forecast stays', async () => {
  const data = { tickers: [covered('NEWX')] };
  assert.match((await open({ scripts: DESK, data })).text(), /\$125\.00 · 9\.5%/, 'the desk refused');
  assert.match((await open({ scripts: DESK, data, desk: { __status: 503 } })).text(), /\$125\.00 · 9\.5%/, 'the desk is down');
});

test('a holding that is not covered falls back to the stored index, then to a research link', async () => {
  const index = { NEWX: { models: [formula] } };
  for (const empty of [null, { tickers: [] }]) {
    assert.match((await open({ data: empty, index })).text(), /Formula only<\/a><br><span class="ph-dim">Model 2027-01-15/);
    assert.match((await open({ data: empty })).text(), /#\/research\/coverage\/NEWX">Research →/);
  }
});

test('research that arrives late does not redraw another section', async () => {
  let release;
  const page = await open({ data: { tickers: [covered('NEWX')] }, prepare: ({ window }) => {
    window.CompounderView = { row: () => null, load: () => new Promise((resolve) => { release = resolve; }) };
  } });
  page.window.PortfolioViz.state.section = 'margin';
  page.element('portfolio-content').innerHTML = 'typing';
  release();
  await page.settle();
  assert.equal(page.text(), 'typing');
});

test('a late redraw keeps the field being typed in, with its text and cursor', async () => {
  let release;
  const page = await open({ data: { tickers: [covered('NEWX')] }, prepare: ({ window }) => {
    window.CompounderView = { row: () => null, load: () => new Promise((resolve) => { release = resolve; }) };
  } });
  const input = (more) => ({ focus() { this.focused = true; }, setSelectionRange(...at) { this.at = at; }, addEventListener() {}, ...more });
  const root = page.element('portfolio-content'), typed = input({ value: 'my vi', selectionStart: 3, selectionEnd: 3 });
  let fields = [input(), typed];
  root.querySelectorAll = (selector) => selector === 'input' ? fields : [];
  page.document.activeElement = typed;
  let html = root.innerHTML;
  Object.defineProperty(root, 'innerHTML', { get: () => html, set(next) { html = next; fields = [input(), input({ value: '' })]; } });
  release();
  await page.settle();
  assert.deepEqual([fields[0].focused, fields[1].focused, fields[1].value, fields[1].at], [undefined, true, 'my vi', [3, 3]]);
});
