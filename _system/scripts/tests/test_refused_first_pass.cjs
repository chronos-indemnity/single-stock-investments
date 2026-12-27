// The stored valuation index is rebuilt by hand. It must not bring back a first-pass number that
// the live row has refused.
const {test,beforeEach}=require('node:test');
const assert=require('node:assert/strict');
const D=require('../../../dashboard/research-data.js');
const series=base=>({low:base-5,base,high:base+5});
const stored=(tier,base)=>({tier,label:tier,reference_only:false,as_of:'2026-12-19',pv:series(base),irr_pct:series(11),currency:'USD'});
const live=(calculation_reason,ticker='PB')=>({ticker,valuation_decision:{calculation_status:'model_gap',research_return_available:false,calculation_reason}});
const refusals=['issuer_forecast_missing; business_kind_needs_own_method:bank',
  'new_financial_report_after_model; business_kind_needs_own_method:broker',
  'first_pass_result_implausible:value_against_price'];

beforeEach(()=>D.setCompletedIndex({companies:{
  PB:{models:[stored('first_pass_screen',111)]},
  MIX:{models:[stored('independent_underwriting',90),stored('cashflow_forecast',80),stored('first_pass_screen',111)]},
}}));

test('a refused company does not show its stored first-pass number',()=>{
  for(const reason of refusals){
    assert.deepEqual(D.completedModels(live(reason)),[]);
    assert.equal(D.bestCompleted(live(reason)),null);
    assert.equal(D.indexedPrimary(live(reason)),null);
  }
});
test('reviewed and other models of a refused company still show',()=>{
  for(const reason of refusals){
    const row=live(reason,'MIX');
    assert.deepEqual(D.completedModels(row).map(m=>m.tier),['independent_underwriting','cashflow_forecast']);
    assert.equal(D.bestCompleted(row).pv.base,90);
    assert.equal(D.indexedPrimary(row).pv.base,90);
  }
});
test('a company that was not refused is unchanged',()=>{
  for(const reason of ['new_financial_report_after_model','annual_capex_missing',undefined]){
    assert.equal(D.bestCompleted(live(reason)).pv.base,111);
    assert.equal(D.indexedPrimary(live(reason)).pv.base,111);
    assert.equal(D.completedModels(live(reason,'MIX')).length,3);
  }
  assert.equal(D.indexedPrimary(live(undefined,'ABSENT')),null);
});
test('a version conflict between the list and the company file does not bring it back',()=>{
  const row={ticker:'PB',valuation_decision:{forecast_id:'new',calculation_status:'model_gap',calculation_reason:refusals[0]}};
  const detail={ticker:'PB',valuation_decision:{forecast_id:'old'},shared_forecast:{calculation_id:'old',status:'model_gap',
    gaps:[{code:'business_kind_needs_own_method:bank'}]}};
  const merged=D.merge(row,detail);
  assert.equal(merged.valuation_decision.calculation_reason,'publication_mismatch');
  assert.equal(D.bestCompleted(merged),null);
});
