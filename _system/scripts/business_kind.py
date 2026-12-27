#!/usr/bin/env python3
"""What kind of business is this? Asked before the operating-cash formula is used.

A bank's operating cash flow is its loan and deposit book, a broker's is client balances, an
insurer's is premium float, and a REIT's ignores the buildings it has to keep buying. None of
them is owner cash, so the first-pass formula must not price them.

Evidence, in order: a short override table, the SEC industry code, then the accounts the company
actually reports. The code alone is not enough: 6200 and 6211 hold both exchanges (a real
cash-flow business) and broker-dealers, and 6199 holds bank holding companies next to miners.

The collector saves the code and the accounts beside each company's financials on every full run.
The committed ``business_kind_evidence.json`` covers a company until then, or when SEC is down.
It sits next to this file because every valuation workflow checks this folder out. After adding
companies, ``python _system/scripts/business_kind.py --refresh`` fills in the missing ones.
"""
from __future__ import annotations

import argparse
import json
import re
import urllib.error
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path

from build_short_quant_screen import PROFILE_OVERRIDES, profile_for

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = Path(__file__).with_name('business_kind_evidence.json')
GAP = 'business_kind_needs_own_method'
# Every kind the operating-cash formula cannot price, as it reads in a sentence.
OWN_METHOD = {'bank': 'a bank', 'lender': 'a lender', 'insurer': 'an insurer',
              'broker': 'a broker-dealer', 'reit': 'a property trust', 'fund': 'a fund'}
BANK_TAGS = ('Deposits', 'InterestIncomeExpenseNet')
CLIENT_TAGS = ('PayablesToCustomers', 'ReceivablesFromCustomers')
# Inside the securities industry codes any one of these marks a broker-dealer: the exchanges
# report none of them. Elsewhere they prove nothing (Kimberly-Clark reports ReceivablesFromCustomers).
BROKER_TAGS = ('BrokerDealerRegulatoryNetCapital', *CLIENT_TAGS, 'SecuritiesBorrowed')
TAGS = (*BANK_TAGS, *BROKER_TAGS)
SECURITIES_SIC = {6200, 6211}
FINANCE_SIC = range(6000, 6800)
# The code cannot settle these on its own.
AMBIGUOUS_SIC = {6199, *SECURITIES_SIC}
# Insurance brokers and agents earn fees and carry no premium float.
INSURANCE_AGENT_SIC = 6411
# Companies whose code and accounts miss the business. The ones already corrected for the short
# screen (AXP, SOFI, SYF, UPST) come from its table.
OVERRIDES = {
    'NU': ('bank', 'Digital bank that EDGAR files under 6199; reports under IFRS, so it has no US account tags.'),
    'XP': ('broker', 'Brokerage filed under 6211; reports under IFRS, so it has no US account tags.'),
    'ETOR': ('broker', 'Brokerage filed under 6211; reports under IFRS, so it has no US account tags.'),
    'BULL': ('broker', 'Webull, a brokerage filed under 6211 that uses none of the usual client-balance tags.'),
    'INVH': ('reit', 'Single-family rental REIT that EDGAR files under 6510.'),
    'AMP': ('insurer', 'Ameriprise consolidates a large life insurer, so operating cash flow is not owner cash.'),
    'APO': ('insurer', 'Apollo consolidates Athene, a large life insurer, so operating cash flow is not owner cash.'),
    'KKR': ('insurer', 'KKR consolidates Global Atlantic, a large life insurer, so operating cash flow is not owner cash.'),
    'INV': ('operating', 'Innventure kept its blank-cheque code (6770) after merging with an operating business.'),
    'KWY': ('operating', 'Kingsway kept an insurer code (6331) but now owns warranty and acquired service companies.'),
}


def account_tags(raw, as_of):
    """Which of TAGS the company reports with a recent nonzero value; None if nothing was readable."""
    gaap = (raw.get('facts') or {}).get('us-gaap')
    if not gaap:
        return None
    def active(tag):
        return any(isinstance(p.get('val'), (int, float)) and p['val'] != 0
                   and re.fullmatch(r'\d{4}-\d{2}-\d{2}', p.get('end', ''))
                   and 0 <= (date.fromisoformat(as_of)-date.fromisoformat(p['end'])).days <= 550
                   and p.get('filed', '9999') <= as_of
                   for values in gaap.get(tag, {}).get('units', {}).values() for p in values)
    return sorted(tag for tag in TAGS if active(tag))


def regulated_kind(tags):
    """Bank or broker from the accounts alone, whatever the industry code says."""
    if all(tag in tags for tag in BANK_TAGS):
        return 'bank'
    if 'BrokerDealerRegulatoryNetCapital' in tags or all(tag in tags for tag in CLIENT_TAGS):
        return 'broker'
    return None


@lru_cache(maxsize=1)
def committed_evidence():
    return json.loads(EVIDENCE.read_text(encoding='utf-8')) if EVIDENCE.is_file() else {}


@lru_cache(maxsize=1)
def _registry():
    path = ROOT/'_system/portfolio/registry.json'
    return (json.loads(path.read_text(encoding='utf-8')).get('holdings') or {}) if path.is_file() else {}


def current_cik(ticker):
    """The SEC company number the ticker stands for today; None when the registry has none."""
    return int(((_registry().get(ticker) or {}).get('download') or {}).get('cik') or 0) or None


def classify(ticker, sic=None, tags=None):
    """(kind, what decided it). ``tags`` is None when nobody has looked, [] when none were found."""
    ticker = str(ticker).upper()
    if ticker in OVERRIDES:
        return OVERRIDES[ticker][0], 'override'
    if ticker in PROFILE_OVERRIDES:
        return ('lender' if PROFILE_OVERRIDES[ticker][0] == 'lender' else 'bank'), 'override'
    if sic is not None and sic != INSURANCE_AGENT_SIC:
        kind = {'fund_or_trust': 'fund', 'real_estate': 'reit', 'lender': 'lender',
                'financial': 'bank' if sic < 6300 else 'insurer'}.get(profile_for(sic))
        if kind:
            return kind, 'industry_code'
    if sic in SECURITIES_SIC and any(tag in BROKER_TAGS for tag in tags or []):
        return 'broker', 'account_tags'
    # An industrial company can use the same tags for customer deposits or its own interest
    # line, so its industry code wins.
    if sic is None or sic in FINANCE_SIC:
        kind = regulated_kind(tags or [])
        if kind:
            return kind, 'account_tags'
    if sic is None or (sic in AMBIGUOUS_SIC and tags is None):
        return 'unknown', 'insufficient_evidence'
    return 'operating', 'industry_code'


def business_kind(ticker, data=None):
    """The kind plus its evidence. ``data`` is the company's saved financial record, if any."""
    cik = current_cik(ticker)
    # A ticker can pass to another company. Its predecessor's code and accounts say nothing about
    # the new one, so evidence under another company number is ignored.
    saved, committed = (row if cik is None or row.get('cik') == cik else {} for row in (
        (data or {}).get('business_evidence') or {}, committed_evidence().get(ticker) or {}))
    # A record collected while SEC was failing may hold only half the evidence.
    sic, tags = (saved[k] if saved.get(k) is not None else committed.get(k) for k in ('sic', 'account_tags'))
    kind, basis = classify(ticker, sic, tags)
    return {'kind': kind, 'basis': basis, 'sic': sic, 'account_tags': tags}


def kind_gap(ticker, data=None):
    """Gap code when the operating-cash formula must not be used, else None. Unknown never blocks."""
    kind = business_kind(ticker, data)['kind']
    return f'{GAP}:{kind}' if kind in OWN_METHOD else None


def kind_reason(gap):
    return f"No model yet: {OWN_METHOD[gap.split(':')[1]]} needs its own method"


def industry_code(submissions):
    code = str(submissions.get('sic') or '')
    return int(code) if code.isdigit() else None


def refresh():
    """Add covered companies the committed file lacks. Codes the short screen already holds are not asked for again."""
    from sec_client import SecClient
    client, as_of = SecClient(), datetime.now(timezone.utc).date().isoformat()

    def read(path):
        return json.loads((ROOT/path).read_text(encoding='utf-8')) if (ROOT/path).is_file() else {}

    def tags(cik):
        try:
            return account_tags(client.get_json(f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json'), as_of)
        except urllib.error.HTTPError as exc:
            if exc.code != 404:
                raise
            return None  # Funds and new registrants have no company facts.

    covered = read('_system/data/shared_valuation_forecasts.json').get('companies') or {}
    known = read('_system/reference/market-data/fundamentals/_sic_map.json')
    rows = dict(committed_evidence())
    for ticker in sorted(covered):
        prior = known.get(ticker) or {}
        cik = current_cik(ticker) or int(prior.get('cik') or 0)
        if not cik or (rows.get(ticker) or {}).get('cik') == cik:
            continue
        try:
            sic = prior['sic'] if prior.get('sic') and int(prior['cik']) == cik else industry_code(
                client.get_json(f'https://data.sec.gov/submissions/CIK{cik:010d}.json'))
            row = {'cik': cik, 'sic': sic}
            if sic is None or sic in FINANCE_SIC:
                row['account_tags'] = tags(cik)
        except (OSError, ValueError) as exc:
            print(f'{ticker}: {type(exc).__name__}: {exc}; run again to retry')
            continue
        rows[ticker] = row
    lines = ',\n'.join(f'{json.dumps(t)}: {json.dumps(rows[t], sort_keys=True)}' for t in sorted(rows))
    EVIDENCE.write_text('{\n'+lines+'\n}\n', encoding='utf-8', newline='\n')
    print(f'{len(rows)} companies in {EVIDENCE.name}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh', action='store_true', required=True)
    parser.parse_args()
    refresh()
