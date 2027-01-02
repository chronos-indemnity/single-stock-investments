'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),crypto=require('node:crypto');
const context={module:{exports:{}},console,URL,TextEncoder,TextDecoder,crypto:crypto.webcrypto};context.globalThis=context;vm.createContext(context);vm.runInContext(fs.readFileSync('dashboard/reverse-split-strategy.js','utf8'),context);const api=context.module.exports;
test('untrusted company names and filing strings are escaped',()=>{assert.equal(api.esc('<img src=x onerror="bad()">'),'&lt;img src=x onerror=&quot;bad()&quot;&gt;');});
test('CSV retains numeric losses and neutralizes text formulas',()=>{const csv=api.csv([{ticker:'=HYPERLINK("x")',company:'a,b',net_pnl:-12.5}]);assert.ok(csv.includes("\"'=HYPERLINK"));assert.ok(csv.includes('"a,b"'));assert.ok(csv.includes('"-12.5"'));});
test('metric units distinguish annual borrow percentages and dollar outcomes',()=>{assert.equal(api.formatMetric('break_even_borrow_apr',2.397269),'239.73%');assert.equal(api.formatMetric('top5_issuer_profit_share',.6797),'67.97%');assert.equal(api.formatMetric('worst_trade',-7202.05),'−$7,202.05');assert.equal(api.formatMetric('mean_monthly_since_first_entry',2129.35),'$2,129.35');assert.equal(api.formatMetric('conditional_profit_to_drawdown',4.487068),'4.4871');assert.equal(api.formatMetric('settlement_tail_accrual',1.5),'$1.50');assert.equal(api.formatMetric('cagr',null),'Unavailable');});
test('charts handle empty, zero and negative observations without invalid SVG',()=>{assert.match(api.chart([],'pnl','empty'),/No marked observations/);for(const points of [[{date:'2024',pnl:0}],[{date:'2024',pnl:-10},{date:'2025',pnl:4}]]){const html=api.chart(points,'pnl','net trading P&L');assert.ok(!html.includes('NaN'));assert.match(html,/role="img"/);assert.match(html,/aria-label="net trading P&amp;L"/);}});
test('snapshot fetch rejects traversal and mixed builds',async()=>{await assert.rejects(api.checked('../private.json'),/Invalid strategy/);context.fetch=async()=>({ok:true,arrayBuffer:async()=>new TextEncoder().encode('{"a":1}').buffer});await assert.rejects(api.checked('summary.json','bad'),/different builds/);});
test('strategy routes consolidate retired Shorts before the shared workbench router',()=>{const html=fs.readFileSync('dashboard/index.html','utf8'),start=html.indexOf('function parseRouteFromHashString(hash) {'),end=html.indexOf('function parseRouteFromHash()',start),source=html.slice(start,end);const routeContext={StrategyWorkbench:{parseRoute:()=>{throw Error('Retired route reached the shared router');}}};vm.createContext(routeContext);vm.runInContext(source,routeContext);
for(const [old,section] of [['#/ideas/short-alpha/backtest','research'],['#/ideas/short-alpha/announcement','research'],['#/ideas/short-alpha/forward','live'],['#/strategies/systematic-shorts/research','research'],['#/strategies/systematic-shorts/risk','assumptions'],['#/strategies/systematic-shorts/overview','overview'],['#/ideas/short-alpha?buyback=TEST','overview'],['#/short-alpha','overview']]){const r=routeContext.parseRouteFromHashString(old);assert.equal(r.view,'reverse-split-strategy');assert.equal(r.reverseSplitStrategySection,section);}
routeContext.StrategyWorkbench.parseRoute=()=>null;for(const section of ['overview','method','execution','drilldown','trades','research','live','metrics','assumptions','comparisons','screen','provenance','replay','priorities']){const r=routeContext.parseRouteFromHashString('#/strategies/reverse-split/'+section);assert.equal(r.view,'reverse-split-strategy');assert.equal(r.reverseSplitStrategySection,section);}assert.match(html,/data-view="reverse-split-strategy"/);assert.match(html,/reverse-split-strategy\.css/);assert.match(html,/reverse-split-strategy\.js/);assert.doesNotMatch(html,/data-view="(?:short-alpha|systematic-shorts)"/);assert.doesNotMatch(html,/<script src="(?:short-profit-program|short-framework-viz|third-plus-[^"]+)\.js/);const registry=JSON.parse(fs.readFileSync('dashboard/display-registry.json','utf8')),live=registry.views.find(r=>r.path==='#/strategies/reverse-split/live');assert.equal(live.frozen,false);assert.equal(live.module,'reverse-split-live.js');});
test('curated research retains announcement comparisons and only relevant filters with verified inputs',()=>{const root='dashboard/data/reverse_split_research/',m=JSON.parse(fs.readFileSync(root+'manifest.json','utf8')),raw=fs.readFileSync(root+m.file);assert.equal(crypto.createHash('sha256').update(raw).digest('hex'),m.sha256);const d=JSON.parse(raw),a=d.announcement;assert.equal(d.authority,'none');assert.equal(a.cases.length,4*3*3*17);assert.deepEqual([...new Set(a.cases.map(r=>r.ordinal))].sort(),['all','first','second','third_plus']);assert.deepEqual([...new Set(d.filter_cases.map(r=>r.h))].sort((a,b)=>a-b),[1,5,10,20]);assert.ok(!a.arms.some(r=>r.requires.some(s=>/rally|weak/.test(s))));for(const r of a.cases){assert.ok(r.signal_pass+r.signal_unknown<=r.candidates);assert.ok(r.feature_covered<=r.candidates);assert.ok(Number.isFinite(r.summary.pnl_without_price_imputation));}assert.ok(d.third_plus.primary.every(r=>['baseline','score60','S1','S2','S3','S4','C1'].includes(r.arm)));assert.equal(d.third_plus.signals.length,4);const selected=d.filter_cases.find(r=>r.h===5&&r.timing==='announcement'&&r.mode==='raw_target'&&r.cost==='base'&&r.rule==='o2_no_veto_no_cash_gate_no_dilution');assert.equal(selected.summary.entered,21);assert.ok(Math.abs(selected.summary.net_pnl-85174.31069869363)<.01);});
test('all 54 archived scenarios verify and reconcile every trade and cash flow',()=>{const root='dashboard/data/reverse_split_strategy/',manifest=JSON.parse(fs.readFileSync(root+'legacy.manifest.json','utf8')),hash=file=>crypto.createHash('sha256').update(fs.readFileSync(root+file)).digest('hex');assert.equal(manifest.scenarios.length,54);assert.equal(hash(manifest.summary.file),manifest.summary.sha256);const doc=JSON.parse(fs.readFileSync(root+manifest.summary.file,'utf8'));assert.equal(doc.default_id,'announcement_h5_raw_target_base');assert.equal(doc.rules.minimum_ordinal,2);assert.equal(doc.rules.minimum_distress_score,60);assert.equal(doc.rules.stop,null);assert.equal(doc.authority,'none');assert.equal(doc.models.length,54);assert.equal(doc.production_policy_changed,false);
 for(const part of manifest.scenarios){assert.equal(hash(part.file),part.sha256,part.file);const raw=fs.readFileSync(root+part.file,'utf8');assert.ok(!/C:[\\/]|THETADATA_API_KEY|account_id|clientId/.test(raw),'private host/broker field published');const d=JSON.parse(raw);assert.equal(d.dataset_version,doc.dataset_version);assert.equal(d.trades.length,d.summary.entered);assert.ok(Math.abs(d.trades.reduce((a,t)=>a+t.net_pnl,0)-d.summary.net_pnl)<.01);assert.equal(d.candidates.filter(r=>r.reason==='admitted').length,d.trades.length);if(!d.summary.funded_performance_valid){assert.equal(d.summary.cagr,null);assert.equal(d.summary.calmar,null);}for(const t of d.trades){assert.ok(t.score>=60&&t.ordinal>=2);assert.ok(t.evidence.every(e=>e.filed<t.entry_date));assert.ok(t.executions.length>=1);assert.ok(Math.abs(t.cashflows.reduce((a,x)=>a+x.amount,0)-t.open_liability-t.net_pnl)<.01);assert.ok(Math.abs(t.gross_pnl-t.execution_cost-t.commission_and_fees-t.borrow_cost-t.net_pnl)<.01);}}
 const d=JSON.parse(fs.readFileSync(root+doc.default_id+'.json','utf8'));assert.equal(d.trades.length,21);assert.equal(d.summary.issuers,20);assert.ok(Math.abs(d.summary.net_pnl-85174.31069869363)<.01);assert.ok(d.summary.peak_margin>6000000);assert.equal(d.summary.funded_performance_valid,false);assert.ok(d.summary.fractional_cover_assumptions>0);
 const settings=new Set(['ordinal','financial','fastStats','causalCarry','target','horizon','cost','cap','ssrMode','startDate','nav','maximumNames','funnel','common_monthly','entry_years']);for(const k of Object.keys(d.summary))assert.ok(settings.has(k)||doc.metric_definitions[k],'undocumented metric: '+k);assert.equal(doc.score_method.signals.length,6);assert.match(doc.score_method.limitations,/not all component scores/);assert.equal(doc.fee_schedule.per_share_allowance,.000003);assert.equal(doc.fee_schedule.TAF_sale_schedule.length,5);
});
test('unified 4-tab view simplifies navigation, enforces single-partial live trailing windows, and preserves standalone replay/priorities drawers',async()=>{
  const plain=v=>JSON.parse(JSON.stringify(v));
  assert.deepEqual(plain(api.sections.map(s=>s[0])),['overview','method','execution','drilldown']);
  assert.deepEqual(plain(api.mapRouteSection('assumptions')),{tab:'method',drawer:''});
  assert.deepEqual(plain(api.mapRouteSection('replay')),{tab:'drilldown',drawer:'book_replay'});
  assert.deepEqual(plain(api.mapRouteSection('priorities')),{tab:'drilldown',drawer:'book_priorities'});
  assert.deepEqual(plain(api.mapRouteSection('live')),{tab:'drilldown',drawer:'live_announcements'});

  // SPX-0DTE single-partial trailing window rule: 12 live sessions emit partial ONCE at w=20, never duplicated at 60/120/252
  const mockLive=Array.from({length:12},(_,i)=>({day:`2026-12-${String(i+1).padStart(2,'0')}`,state:i%3===0?'closed':'no_fill',entry:1500,pnl:125}));
  const trail=api.computeLiveTrailingWindows(mockLive);
  assert.equal(trail['5'].status,'complete');
  assert.equal(trail['20'].status,'partial');
  assert.equal(trail['60'].status,'insufficient');
  assert.equal(trail['120'].status,'insufficient');
  assert.equal(trail['252'].status,'insufficient');

  // Render all 4 unified tabs with mock fetch
  const sampleUnified={
    schema:'reverse_split_unified.v1',authority:'none',research_only:true,
    calendar_range:{start:'2023-01-03',end:'2026-10-12',sessions:947},
    runs:[{
      id:'paper_v2_5sleeve_1500',label:'Paper v2',role_note:'Test note',ticket_cap_usd:1500,
      summary:{closed:235,open:0,issuers:185,win_rate_pct:66.4,avg_positions:1.75,days_ge_5:77,median_sale_usd:775,sold_usd:187585,gross_usd:28804,friction_stress_usd:11029,friction_base_usd:4188,borrow_stress_usd:8365,borrow_base_usd:3209,stress_pnl_usd:9410,base_pnl_usd:21406,stress_ret_on_sold_pct:5.02,base_ret_on_sold_pct:11.41,stress_dd_usd:-3909,base_dd_usd:-3226,worst_trade_usd:-2188,candidates:772},
      trailing:{stress:{'5':{status:'complete',start_day:'2026-10-06',end_day:'2026-10-12',closed_trades:2,marked_pnl_usd:140,return_on_sold_pct:9.3,max_dd_in_window_usd:-20}},base:{}},
      monthly:{stress:[{year:'2026',months:[100,-50,200,null,null,null,null,null,null,null,null,null],ytd:250}],base:[]},
      daily:[{day:'2026-10-09',stress:9200,base:21000,stress_dd:-500,base_dd:-300},{day:'2026-10-12',stress:9410,base:21406,stress_dd:-200,base_dd:-100}],
      decision_counts:{entered:235,expensive:67,missing_mark_or_overdue:21},
      trades:[{key:'repeat/1/TEST/2026-10-05',kind:'repeat',cik:'1',symbol:'TEST',entry:'2026-10-05',scheduled:'2026-10-09',exit:'2026-10-09',trigger:'deadline',shares:100,requested:1500,sold:800,price:8,partial_entry:true,restricted_shares:20,first_sec:12,last_sec:440,apr:0.35,inventory:5000,cover_cost:500,open_liability:0,observed_days:5,modeled_days:0,commissions:2,borrow_base:5,borrow_stress:5,friction_base:15,friction_stress:40,gross:300,base:280,stress:255,stress_ret_pct:31.88,peak_loss:40,worst_gap:10,delay:0,residual_check:0}]
    }],
    sleeves:[{id:'repeat',label:'Repeat splits',status:'LIVE ON NY4',status_tone:'live',trigger:'2+',clock:'09:25',hold:'5d',sizing:'$1.5k'}],
    parameter_provenance:[{id:'entry_execution',parameter:'Post-Auction 1s Entry',live_ny4:'09:30-09:31',paper_v2:'15m 0.96x',plain_rule:'Skip auction',why_derived:'83% drop',headline_impact:'+$9,410',case_studies:['DBGI'],ablation_columns:['Rule','Net'],ablation_rows:[['15m','+$9,410']]}],
    execution_calibration:{hour1_share_in_first_60s:0.0131,hour1_share_in_min_2_to_30:0.6252,windows:[{window:'confirm_peg96_15m',filled_count:350,candidates:359,full_target_fills:118,fills_ge_750_usd:170,pct_fills_ge_750:0.4857,median_sale_usd:695,total_deployed_usd:282192,median_fill_px_vs_open_pct:0.11}]},
    borrow_calibration:{flex_validated_rows:40017,collateral_formula:'ceil(1.02*mark)',verified_conid_or_cusip_signals:854,total_signals:1086,oct_dec_2026_live_bridge:{contemporaneous_ibkr_snapshots:54,tracked_candidates:155,overall_listed_in_ibkr_ftp_pct:0.8581,overall_positive_supply_pct:0.8323,completed_executable_mean_net_return:0.1961,completed_executable_count:42},prospective_20270104_genesis:{protocol_id:'short_portfolio_prospective.v2',protocol_sha256:'b2cbc7e8d0e1f031',latest_snapshot:'2027-01-01T212650Z',universe_symbols:4634,evaluated_count:20,accepted_count:0,rejected_count:20},monte_carlo_haircuts:[{locate_regime:'calibrated_oos_locate_prob',expected_trades:187.1,expected_base_pnl:17421,expected_stress_pnl:8339,p05_stress_pnl:5015,p95_stress_pnl:11980,prob_positive_stress_pnl:1}]},
    reason_taxonomy:[{code:'expensive',tier:'rule_fired',meaning:'APR > 100%'},{code:'missing_mark_or_overdue',tier:'data_gap',meaning:'Containment'}]
  };
  context.fetch=async(url)=>{
    if(String(url).includes('short-unified/data.json'))return {ok:true,json:async()=>sampleUnified};
    if(String(url).includes('rs-pilot?history=1'))return {ok:true,json:async()=>({mode:'live_history',sessions:mockLive})};
    return {ok:false,status:503};
  };
  const makeHost=()=>({isConnected:true,matches:()=>true,dataset:{},addEventListener(){},removeAttribute(){},setAttribute(){},querySelector:()=>null});
  const hOv=makeHost();await api.attach(hOv,{section:'overview'});
  assert.match(hOv.innerHTML,/data-rss-section="overview" aria-pressed="true"/);
  assert.match(hOv.innerHTML,/Rolling Trailing Windows/);
  assert.match(hOv.innerHTML,/PARTIAL/);

  api.setSection(hOv,'method');
  assert.match(hOv.innerHTML,/data-rss-section="method" aria-pressed="true"/);
  assert.match(hOv.innerHTML,/Parameter Provenance Ledger/);
  assert.match(hOv.innerHTML,/Post-Auction 1s Entry/);

  api.setSection(hOv,'execution');
  assert.match(hOv.innerHTML,/data-rss-section="execution" aria-pressed="true"/);
  assert.match(hOv.innerHTML,/Monte Carlo Locate-Rejection Stress/);

  api.setSection(hOv,'priorities');
  assert.match(hOv.innerHTML,/data-rss-section="drilldown" aria-pressed="true"/);
  assert.match(hOv.innerHTML,/iframe .*src="short-priorities\/"/);
  assert.equal((hOv.innerHTML.match(/short-priorities\/[a-z0-9_]+\.csv" download/g)||[]).length,14);

  api.setSection(hOv,'replay');
  assert.match(hOv.innerHTML,/iframe .*src="short-replay\/"/);
  assert.equal((hOv.innerHTML.match(/short-replay\/[a-z0-9_]+\.csv" download/g)||[]).length,7);
});
