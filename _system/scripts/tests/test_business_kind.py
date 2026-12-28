"""Which businesses the operating-cash formula may price, and which of its results may be published."""
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import automatic_forecast_model as model
import autonomous_compounders as ac
import business_kind as bk
import refresh_shared_forecasts as refresh
from test_autonomous_compounders import inputs
from test_shared_valuation_forecast import sourced_market, sourced_quote

DAY = '2026-10-26'


def company_facts(*tags, end='2026-06-30', value=5):
    row = {'val': value, 'end': end, 'filed': '2026-08-01'}
    return {'facts': {'us-gaap': {'Assets': {'units': {'USD': [row]}}, **{t: {'units': {'USD': [row]}} for t in tags}}}}


def record(sic=None, *tags):
    """A company with good operating cash flow, so only its kind can stop the formula."""
    return {**inputs(), 'business_evidence': {'sic': sic, 'account_tags': bk.account_tags(company_facts(*tags), DAY)}}


@pytest.mark.parametrize('data,kind', [
    (record(None, 'Deposits', 'InterestIncomeExpenseNet'), 'bank'),
    (record(6022), 'bank'),
    (record(6199, 'Deposits', 'InterestIncomeExpenseNet'), 'bank'),
    (record(6200, 'ReceivablesFromCustomers', 'SecuritiesBorrowed'), 'broker'),
    (record(None, 'PayablesToCustomers', 'ReceivablesFromCustomers'), 'broker'),
    (record(6798), 'reit'),
    (record(6331), 'insurer'),
    (record(6141), 'lender'),
    (record(6221), 'fund'),
])
def test_other_kinds_of_business_get_a_reason_and_no_forecast(data, kind):
    assert model.build('TEST', data, {}, DAY) is None
    assert model.missing_inputs('TEST', data, {}, DAY) == ['business_kind_needs_own_method:'+kind]


@pytest.mark.parametrize('data,kind', [
    (record(6200), 'operating'),  # An exchange: the same code as a broker, none of its accounts.
    (record(6199), 'operating'),
    (record(6411), 'operating'),  # Insurance brokers earn fees.
    (record(2670, 'ReceivablesFromCustomers'), 'operating'),
    (record(5311, 'Deposits', 'InterestIncomeExpenseNet'), 'operating'),
    (inputs(), 'unknown'),
    ({**inputs(), 'business_evidence': {'sic': 6211}}, 'unknown'),  # Nobody has read its accounts.
])
def test_operating_and_unknown_businesses_are_priced_as_before(data, kind):
    assert bk.business_kind('TEST', data)['kind'] == kind
    assert model.build('TEST', data, {}, DAY)
    assert model.missing_inputs('TEST', data, {}, DAY) == ['issuer_forecast_missing']


def test_override_beats_an_industry_code_that_misses_the_bank():
    assert bk.classify('AXP', 6199, []) == ('bank', 'override')
    assert bk.classify('UPST', 6199, []) == ('lender', 'override')
    assert model.build('AXP', record(6199), {}, DAY) is None
    row = ac.estimate('AXP', inputs(), DAY)
    assert row['status'] == 'data_unavailable' and row['forward_irr_pct'] is None
    assert row['blockers'] == ['No model yet: a bank needs its own method']


@pytest.mark.parametrize('ticker,sic,tags,kind', [
    ('BULL', 6211, [], 'broker'), ('KKR', 6282, [], 'insurer'), ('APO', 6282, [], 'insurer'),
    ('AMP', 6282, ['Deposits'], 'insurer'), ('INV', 6770, None, 'operating'), ('KWY', 6331, [], 'operating'),
])
def test_companies_their_own_filings_misdescribe(ticker, sic, tags, kind):
    assert bk.classify(ticker, sic, tags) == (kind, 'override')


def test_evidence_under_another_company_number_is_ignored(monkeypatch):
    data = {**inputs(), 'business_evidence': {'cik': 1, 'sic': 6022, 'account_tags': []}}
    monkeypatch.setattr(bk, 'committed_evidence', lambda: {'TEST': {'cik': 1, 'sic': 6022}})
    monkeypatch.setattr(bk, 'current_cik', lambda ticker: 1)
    assert bk.business_kind('TEST', data)['kind'] == 'bank'
    monkeypatch.setattr(bk, 'current_cik', lambda ticker: 2)
    assert bk.business_kind('TEST', data) == {'kind': 'unknown', 'basis': 'insufficient_evidence', 'sic': None, 'account_tags': None}
    data['business_evidence'] = {'cik': 2, 'sic': 3674, 'account_tags': []}
    assert bk.business_kind('TEST', data)['kind'] == 'operating'


def test_old_or_zero_balances_are_not_evidence_and_an_unreadable_filer_is_not_empty():
    assert bk.account_tags(company_facts('Deposits', end='2023-12-31'), DAY) == []
    assert bk.account_tags(company_facts('Deposits', value=0), DAY) == []
    assert bk.account_tags({'facts': {'ifrs-full': {}}}, DAY) is None


def test_committed_evidence_separates_the_companies_that_were_priced_wrongly():
    # Without this file every bank turns unknown, which blocks nothing.
    kinds = {t: bk.business_kind(t)['kind'] for t in (
        'FCNCA', 'GBCI', 'HOMB', 'NIC', 'ONB', 'PB', 'SBCF', 'SSB', 'UBSI', 'RJF', 'SNEX', 'PSA',
        'CME', 'ICE', 'CBOE', 'NDAQ', 'MIAX', 'BRO', 'KMB')}
    assert [t for t, k in kinds.items() if k == 'bank'] == ['FCNCA', 'GBCI', 'HOMB', 'NIC', 'ONB', 'PB', 'SBCF', 'SSB', 'UBSI']
    assert [t for t, k in kinds.items() if k == 'broker'] == ['RJF', 'SNEX'] and kinds['PSA'] == 'reit'
    assert all(kinds[t] == 'operating' for t in ('CME', 'ICE', 'CBOE', 'NDAQ', 'MIAX', 'BRO', 'KMB'))


def test_collection_saves_the_evidence_and_a_failed_request_keeps_the_last_one(tmp_path, monkeypatch):
    entry = {'download': {'cik': 1}}
    monkeypatch.setattr(ac, 'provider_facts', lambda *a: inputs()['facts'])
    served = {'companyfacts': company_facts('Deposits', 'InterestIncomeExpenseNet'), 'submissions': {'sic': '6022'}}
    monkeypatch.setattr(ac._PRIMARY_SEC_CLIENT, 'get_json', lambda url, **k: served['companyfacts' if 'companyfacts' in url else 'submissions'])
    refresh.refresh_missing_model_inputs('TEST', {}, tmp_path, DAY, {'TEST': entry})
    path = tmp_path/refresh.FUNDAMENTALS/'TEST.json'
    expected = {'cik': 1, 'sic': 6022, 'account_tags': ['Deposits', 'InterestIncomeExpenseNet']}
    assert json.loads(path.read_text(encoding='utf-8'))['business_evidence'] == expected

    def down(url, **k):
        raise OSError('SEC unavailable')
    monkeypatch.setattr(ac._PRIMARY_SEC_CLIENT, 'get_json', down)
    monkeypatch.setattr(ac, 'issuer_history', lambda prior, *a: prior)
    refresh.refresh_missing_model_inputs('TEST', {}, tmp_path, '2026-10-27', {'TEST': entry})
    assert json.loads(path.read_text(encoding='utf-8'))['business_evidence'] == expected
    # The ticker now belongs to another company: nothing carries over, even with SEC down.
    refresh.refresh_missing_model_inputs('TEST', {}, tmp_path, '2026-10-28', {'TEST': {'download': {'cik': 2}}})
    assert 'business_evidence' not in json.loads(path.read_text(encoding='utf-8'))


@pytest.mark.parametrize('value,price,pct,code', [
    (110, 100, 11, None), (20, 100, -25, None), (500, 100, 25, None), (110, 100, None, None),
    (110, None, None, 'first_pass_result_implausible:no_verified_price'),
    (19, 100, -16, 'first_pass_result_implausible:value_against_price'),
    (501, 100, 24, 'first_pass_result_implausible:value_against_price'),
    (90, 100, -25.1, 'first_pass_result_implausible:return'),
    (300, 100, 25.1, 'first_pass_result_implausible:return'),
])
def test_sanity_bounds(value, price, pct, code):
    assert model.implausible_result(value, price, pct) == code


@pytest.mark.parametrize('price,published', [(100, True), (5, False), (5000, False)])
def test_an_implausible_result_leaves_no_number_behind(tmp_path, price, published):
    def save(folder, data):
        path = tmp_path/folder/'TEST.json'
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(data), encoding='utf-8')
    quote = sourced_quote(value=price)
    save(refresh.FUNDAMENTALS, {**inputs(), 'model_anchor': DAY})
    save(refresh.QUOTES, {'quote': quote, 'corporate_actions': sourced_market(quote=quote)})
    f = refresh.calculate('TEST', tmp_path, DAY)
    assert f['business_kind']['kind'] == 'unknown'
    assert (f['status'] == 'available') is published
    if published:
        assert f['forward_irr_pct']['base'] is not None and f['gaps'] == []
        return
    assert f['status'] == 'model_gap'
    assert [g['code'].split(':')[0] for g in f['gaps']] == ['first_pass_result_implausible']
    # research-data.js would show an audit_only_ or undated model value as a completed estimate.
    assert not any(k.startswith('audit_only_') for k in f)
    for name in ('forward_irr_pct', 'present_value_today_per_share', 'model_present_value_per_share'):
        assert set(f[name].values()) == {None}
    assert not (f['buy_prices'] or f['forward_cashflow_schedule'] or f['components'] or f['reconciliation']['passed'])


def test_the_dashboard_has_a_label_for_every_new_gap():
    text = (Path(__file__).resolve().parents[3]/'dashboard/valuation-viz.js').read_text(encoding='utf-8')
    for kind in bk.OWN_METHOD:
        gap = f'{bk.GAP}:{kind}'
        assert f"'{gap}':'{bk.kind_reason(gap)}.'" in text
    assert re.search(r"\b"+model.IMPLAUSIBLE+r":'", text)
