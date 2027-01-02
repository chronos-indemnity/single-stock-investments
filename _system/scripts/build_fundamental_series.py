#!/usr/bin/env python3
"""Build per-ticker fundamental time series from SEC XBRL companyfacts.

Free, deterministic, zero-token source of quarterly fundamentals for every US
ticker with a CIK. Each datapoint carries a real fiscal period end and fiscal
period label (Q1-Q4/FY) straight from the XBRL filing, which eliminates the
extraction-date/scope-mixing artifacts that plagued filing_facts series.

US issuers are read from ``us-gaap``. Foreign private issuers that file
IFRS in a 40-F or 20-F (Franco-Nevada, Wheaton, Brookfield) are read from
``ifrs-full`` when that series is newer than the US-GAAP series.

Output: _system/reference/market-data/fundamentals/{TICKER}.json
        _system/reference/market-data/fundamentals/_index.json (coverage)

Cache policy: a ticker is re-fetched when the ``fetched_at`` recorded inside its
cache file is older than --max-age-days (default 7). The file's modification
time is never used for this: a fresh CI checkout stamps every file with the
checkout time, which made ten-week-old accounts look new.

A scheduled run reads at most MAX_PER_RUN companies, never-read ones first and
then the rest in an order that changes daily. It stops early after READ_BUDGET_S seconds or
MAX_FAILURES_IN_A_ROW failed refreshes, so neither a backlog nor a slow SEC can
use up the nightly rebuild's time. Companies not reached wait for the next run.

Exit code: 1 only when there are no companies to read. A failed SEC read is a
warning, because a non-zero exit stops every later step of the nightly rebuild.
Accounts that stay old show as stale through accounts_read_at().
"""
from __future__ import annotations

import argparse
import json
import math
import random
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from sec_client import sec_user_agent

ROOT = Path(__file__).resolve().parents[2]
REGISTRY_PATH = ROOT / "_system" / "portfolio" / "registry.json"
US_TICKER_CONFIG = ROOT / "_system" / "scripts" / "us_ticker_config.json"
FUNDAMENTALS_DIR = ROOT / "_system" / "reference" / "market-data" / "fundamentals"
CIK_MAP_CACHE = FUNDAMENTALS_DIR / "_sec_ticker_cik_map.json"

USER_AGENT = sec_user_agent()
REQUEST_DELAY_S = 0.15
CIK_MAP_MAX_AGE_DAYS = 30
# About two minutes of requests. One seventh of the universe (~115) is due on
# an ordinary night, so this also clears a full backlog in about five nights.
MAX_PER_RUN = 200
# One read can wait 30 seconds, so a hanging SEC would otherwise hold 200 reads
# for over an hour and a half.
READ_BUDGET_S = 300
MAX_FAILURES_IN_A_ROW = 10
# The date published for the whole set is one that this share of companies meet.
# A few issuers never have usable XBRL and must not hold the date back forever.
CURRENT_SHARE = 0.9
# The weekly refresh plus three nights of slack. The Inflections page and its
# feed-status row use the same limit.
ACCOUNTS_STALE_DAYS = 10

# Canonical metric -> ordered list of us-gaap tags (first hit wins per period).
METRIC_TAGS: dict[str, list[str]] = {
    "revenues": [
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "RevenueFromContractWithCustomerIncludingAssessedTax",
        "Revenues",
        "SalesRevenueNet",
        "SalesRevenueServicesNet",
        "SalesRevenueGoodsNet",
    ],
    "operating_income": ["OperatingIncomeLoss"],
    "net_income": ["NetIncomeLoss"],
    "eps_basic": ["EarningsPerShareBasic"],
    "cfo": ["NetCashProvidedByUsedInOperatingActivities"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue"],
    "total_assets": ["Assets"],
    "stockholders_equity": [
        "StockholdersEquity",
        "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
    ],
    "long_term_debt": ["LongTermDebtNoncurrent", "LongTermDebt"],
}

# Same canonical metrics on the IFRS taxonomy used by 40-F and 20-F filers.
# Within a namespace the newest period still wins, then the longer series.
IFRS_METRIC_TAGS: dict[str, list[str]] = {
    "revenues": ["Revenue", "RevenueFromContractsWithCustomers"],
    "operating_income": ["ProfitLossFromOperatingActivities"],
    "net_income": ["ProfitLossAttributableToOwnersOfParent", "ProfitLoss"],
    "eps_basic": ["BasicEarningsLossPerShare"],
    "cfo": ["CashFlowsFromUsedInOperatingActivities"],
    "cash": ["CashAndCashEquivalents"],
    "total_assets": ["Assets"],
    "stockholders_equity": ["EquityAttributableToOwnersOfParent", "Equity"],
    "long_term_debt": ["LongtermBorrowings", "NoncurrentBorrowings"],
}

# Flow metrics come from duration facts; balance metrics from instant facts.
FLOW_METRICS = {"revenues", "operating_income", "net_income", "eps_basic", "cfo"}

ACCEPTED_FORMS = {"10-Q", "10-K", "10-Q/A", "10-K/A", "20-F", "40-F", "6-K"}


def load_json(path: Path, default=None):
    if not path.exists():
        return default if default is not None else {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default if default is not None else {}


def fetch_json(url: str) -> dict | None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"})
    try:
        import gzip
        import io

        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
            if resp.headers.get("Content-Encoding") == "gzip":
                raw = gzip.GzipFile(fileobj=io.BytesIO(raw)).read()
            return json.loads(raw)
    except Exception:
        return None


def file_age_days(path: Path) -> float | None:
    if not path.exists():
        return None
    return (time.time() - path.stat().st_mtime) / 86400.0


def read_age_days(stamp) -> float | None:
    """Days since the accounts were read. None when the date cannot be trusted."""
    try:
        read_at = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return None
    if read_at.tzinfo is None:
        read_at = read_at.replace(tzinfo=timezone.utc)
    age = (datetime.now(timezone.utc) - read_at).total_seconds() / 86400.0
    return age if age >= 0 else None


def accounts_read_at(stamps) -> str | None:
    """The date on or after which CURRENT_SHARE of the companies were read.

    Not the newest date, which one company can move, and not the build time.
    A company with no cached accounts counts as never read.
    """
    newest_first = sorted((str(stamp or "") for stamp in stamps), reverse=True)
    if not newest_first:
        return None
    return newest_first[math.ceil(CURRENT_SHARE * len(newest_first)) - 1] or None


def cached_accounts_read_at(root: Path = ROOT) -> str | None:
    """accounts_read_at() for the committed cache, without any network call.

    An index written before the date was recorded has no value, so work it out
    from the read dates inside the company files.
    """
    folder = root / "_system" / "reference" / "market-data" / "fundamentals"
    recorded = load_json(folder / "_index.json").get("accounts_read_at")
    if recorded:
        return recorded
    ciks = resolve_ciks(root=root, sec_map=load_json(folder / CIK_MAP_CACHE.name))
    return accounts_read_at(load_json(folder / f"{t}.json").get("fetched_at") for t in ciks)


def accounts_date_behind(kpi_trends: dict, root: Path = ROOT) -> str | None:
    """When the accounts behind a kpi_trends file were read. None when unknown.

    A file built before the date was recorded gets the cache's date, unless the
    cache was read after that file was built: those accounts are not in it.
    """
    recorded = kpi_trends.get("accounts_read_at")
    if recorded:
        return recorded
    cached = cached_accounts_read_at(root)
    return cached if cached and cached <= str(kpi_trends.get("generated_at") or "") else None


def sec_cik_map(*, max_age_days: float = CIK_MAP_MAX_AGE_DAYS) -> dict[str, str]:
    """ticker -> zero-padded CIK from the SEC's public map, cached."""
    age = file_age_days(CIK_MAP_CACHE)
    if age is not None and age < max_age_days:
        return load_json(CIK_MAP_CACHE, {})
    doc = fetch_json("https://www.sec.gov/files/company_tickers.json")
    if not doc:
        return load_json(CIK_MAP_CACHE, {})
    out = {}
    for row in doc.values():
        ticker = str(row.get("ticker") or "").upper()
        cik = row.get("cik_str")
        if ticker and cik:
            out[ticker] = f"{int(cik):010d}"
    CIK_MAP_CACHE.parent.mkdir(parents=True, exist_ok=True)
    CIK_MAP_CACHE.write_text(json.dumps(out, indent=0, sort_keys=True) + "\n", encoding="utf-8")
    return out


def resolve_ciks(*, root: Path = ROOT, sec_map: dict[str, str] | None = None) -> dict[str, str]:
    """ticker -> 10-digit CIK for every holding we can resolve.

    Pass ``sec_map`` to use that ticker map as it is and stay offline.
    """
    reg = load_json(root / REGISTRY_PATH.relative_to(ROOT), {})
    us_cfg = load_json(root / US_TICKER_CONFIG.relative_to(ROOT), {})
    holdings = reg.get("holdings") or {}
    out: dict[str, str] = {}
    for ticker, holding in holdings.items():
        cik = (holding.get("download") or {}).get("cik") or (us_cfg.get(ticker) or {}).get("cik")
        if cik:
            try:
                out[ticker] = f"{int(str(cik).strip()):010d}"
                continue
            except ValueError:
                pass
        market = (holding.get("market") or "").upper()
        if market in {"US", "OTC"}:
            if sec_map is None:
                sec_map = sec_cik_map()
            mapped = sec_map.get(ticker.upper()) or sec_map.get(ticker.upper().replace(".", "-"))
            if mapped:
                out[ticker] = mapped
    return out


def duration_days(start: str | None, end: str | None) -> int | None:
    try:
        d0 = datetime.strptime(str(start)[:10], "%Y-%m-%d")
        d1 = datetime.strptime(str(end)[:10], "%Y-%m-%d")
    except (TypeError, ValueError):
        return None
    return (d1 - d0).days


# Duration classes for flow facts, in days. Filers report Q1 as a quarter and
# then six-, nine- and twelve-month cumulative figures, so Q2, Q3 and Q4 only
# exist as differences between consecutive cumulative facts.
DURATION_CLASSES = (("q", 70, 100), ("h", 160, 200), ("n", 250, 290), ("y", 340, 380))
PRIOR_CLASS = {"h": "q", "n": "h", "y": "n"}
# Per-share figures are not additive across periods (the share count moves),
# so they are never derived by subtraction.
NON_ADDITIVE_METRICS = {"eps_basic"}


def _duration_class(days: int | None) -> str | None:
    if days is None:
        return None
    for name, low, high in DURATION_CLASSES:
        if low <= days <= high:
            return name
    return None


def _one_quarter_before(end: str, candidates: dict[str, dict]) -> dict | None:
    """The cumulative fact whose period ends about one quarter before ``end``."""
    try:
        anchor = datetime.strptime(end, "%Y-%m-%d")
    except ValueError:
        return None
    best = None
    best_gap = None
    for period, point in candidates.items():
        try:
            gap = (anchor - datetime.strptime(period, "%Y-%m-%d")).days
        except ValueError:
            continue
        if 75 <= gap <= 105 and (best_gap is None or abs(gap - 91) < abs(best_gap - 91)):
            best, best_gap = point, gap
    return best


def derive_quarters(classes: dict[str, dict[str, dict]], *, additive: bool = True) -> dict[str, dict]:
    """Quarterly points: reported quarters plus YTD differences for the rest.

    Q2 = six-month minus Q1, Q3 = nine-month minus six-month, Q4 = annual
    minus nine-month. A derived point carries ``derived: "ytd_difference"``
    and the two filings it came from. A reported quarter always wins.
    """
    quarters = dict(classes.get("q") or {})
    if not additive:
        return quarters
    for longer in ("h", "n", "y"):
        for end, point in (classes.get(longer) or {}).items():
            if end in quarters:
                continue
            prior = _one_quarter_before(end, classes.get(PRIOR_CLASS[longer]) or {})
            if prior is None:
                continue
            quarters[end] = {
                "period": end,
                "value": float(point["value"]) - float(prior["value"]),
                "fy": point.get("fy"),
                "fp": point.get("fp"),
                "form": point.get("form"),
                "filed": max(str(point.get("filed") or ""), str(prior.get("filed") or "")),
                "tag": point.get("tag"),
                "derived": "ytd_difference",
                "from_periods": [prior["period"], end],
            }
    return quarters


def _unit_rank(unit: str, *, per_share: bool) -> tuple[int, int, str]:
    """USD before CAD. Per-share metrics prefer a ``/shares`` unit."""
    key = str(unit or "").upper().replace(" ", "")
    is_share = key.endswith("/SHARES") or key == "SHARES"
    currency = key.split("/")[0]
    currency_rank = {"USD": 0, "CAD": 1, "EUR": 2}.get(currency, 9)
    kind_rank = 0 if is_share == per_share else 1
    return (kind_rank, currency_rank, key)


def _currency_name(unit: str) -> str:
    return str(unit or "").split("/")[0].upper()


def _series_from_facts(
    facts: list,
    tag: str,
    *,
    is_flow: bool,
    additive: bool,
) -> dict[str, dict]:
    classes: dict[str, dict[str, dict]] = {name: {} for name, _, _ in DURATION_CLASSES}
    by_period: dict[str, dict] = {}
    for fact in facts:
        form = str(fact.get("form") or "")
        if form not in ACCEPTED_FORMS:
            continue
        end = str(fact.get("end") or "")[:10]
        if not end:
            continue
        val = fact.get("val")
        if val is None:
            continue
        bucket = by_period
        if is_flow:
            klass = _duration_class(duration_days(fact.get("start"), fact.get("end")))
            if klass is None:
                continue
            bucket = classes[klass]
        filed = str(fact.get("filed") or "")
        prev = bucket.get(end)
        if prev is None or filed > prev["filed"]:
            bucket[end] = {
                "period": end,
                "value": float(val),
                "fy": fact.get("fy"),
                "fp": fact.get("fp"),
                "form": form,
                "filed": filed,
                "tag": tag,
            }
    if is_flow:
        return derive_quarters(classes, additive=additive)
    return by_period


def series_for_tag(
    gaap: dict,
    tag: str,
    *,
    is_flow: bool,
    additive: bool = True,
    prefer_one_unit: bool = False,
    per_share: bool = False,
) -> dict[str, dict]:
    """Extract one tag into period -> point dict.

    Balance metrics keep instant values. Flow metrics keep every duration
    class and are reduced to quarters by ``derive_quarters``.

    ``prefer_one_unit`` (IFRS) keeps a single currency so USD and CAD facts
    are not mixed. US-GAAP leaves this off and keeps the prior tie-break.
    """
    node = gaap.get(tag)
    if not node:
        return {}
    units = node.get("units") or {}
    if prefer_one_unit:
        ordered = sorted(units, key=lambda unit: _unit_rank(unit, per_share=per_share))
        chosen = None
        for unit in ordered:
            parsed = _series_from_facts(
                units[unit], tag, is_flow=is_flow, additive=additive
            )
            if parsed:
                chosen = (unit, parsed)
                break
        if chosen is None:
            return {}
        unit_name, parsed = chosen
        currency = _currency_name(unit_name)
        if currency and currency != "USD":
            for point in parsed.values():
                point["currency"] = currency
        return parsed
    merged: list = []
    for unit_vals in units.values():
        merged.extend(unit_vals)
    return _series_from_facts(merged, tag, is_flow=is_flow, additive=additive)


def _best_tag_series(
    block: dict,
    tags: list[str],
    *,
    is_flow: bool,
    additive: bool,
    prefer_one_unit: bool,
    per_share: bool,
) -> dict[str, dict]:
    """Newest period wins, then the longer series. Same rule as before."""
    best: dict[str, dict] = {}
    best_latest = ""
    for tag in tags:
        by_period = series_for_tag(
            block,
            tag,
            is_flow=is_flow,
            additive=additive,
            prefer_one_unit=prefer_one_unit,
            per_share=per_share,
        )
        if not by_period:
            continue
        latest = max(by_period)
        if latest > best_latest or (latest == best_latest and len(by_period) > len(best)):
            best_latest = latest
            best = by_period
    return best


def extract_metric_series(facts: dict, metric: str) -> list[dict]:
    """Quarterly series for one metric from companyfacts.

    Flow metrics keep only ~quarter-length durations (70-100 days) so YTD and
    annual figures never mix into the series. Balance metrics keep instant
    values at each period end. When multiple tags carry the same metric, pick
    the tag whose series extends to the latest fiscal period (avoids stale
    tags like legacy Revenues blocking RevenueFromContractWithCustomer*).

    An IFRS series is used when it has no US-GAAP counterpart, or when its
    latest period is newer (then longer). A non-USD series records ``currency``.
    """
    root = facts.get("facts") or {}
    is_flow = metric in FLOW_METRICS
    additive = metric not in NON_ADDITIVE_METRICS
    per_share = metric in NON_ADDITIVE_METRICS
    gaap = _best_tag_series(
        root.get("us-gaap") or {},
        METRIC_TAGS[metric],
        is_flow=is_flow,
        additive=additive,
        prefer_one_unit=False,
        per_share=per_share,
    )
    ifrs = _best_tag_series(
        root.get("ifrs-full") or {},
        IFRS_METRIC_TAGS.get(metric) or [],
        is_flow=is_flow,
        additive=additive,
        prefer_one_unit=True,
        per_share=per_share,
    )
    chosen = gaap
    taxonomy = "us-gaap"
    if ifrs:
        gaap_latest = max(gaap) if gaap else ""
        ifrs_latest = max(ifrs)
        if (
            not gaap
            or ifrs_latest > gaap_latest
            or (ifrs_latest == gaap_latest and len(ifrs) > len(gaap))
        ):
            chosen = ifrs
            taxonomy = "ifrs-full"
    rows = [chosen[key] for key in sorted(chosen)]
    if taxonomy == "ifrs-full":
        for row in rows:
            row["taxonomy"] = "ifrs-full"
    return rows


def drop_discontinued_series(metrics: dict[str, list[dict]]) -> dict[str, list[dict]]:
    """Drop a tag whose last fact is more than two years behind the rest.

    FNV's long-term borrowings tag stops in 2019 while revenue and cash are
    current. A metric that is one quarter behind the balance sheet stays.
    """
    if not metrics:
        return metrics
    freshest = max(series[-1]["period"] for series in metrics.values() if series)
    fresh_dt = datetime.strptime(freshest, "%Y-%m-%d")
    return {
        name: series
        for name, series in metrics.items()
        if series and (fresh_dt - datetime.strptime(series[-1]["period"], "%Y-%m-%d")).days <= 730
    }


def build_ticker(ticker: str, cik: str) -> dict | None:
    facts = fetch_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json")
    if not facts:
        return None
    metrics: dict[str, list[dict]] = {}
    for metric in METRIC_TAGS:
        series = extract_metric_series(facts, metric)
        if len(series) >= 2:
            metrics[metric] = series[-24:]
    metrics = drop_discontinued_series(metrics)
    if not metrics:
        return None
    taxonomy = "ifrs-full" if any(
        point.get("taxonomy") == "ifrs-full"
        for series in metrics.values()
        for point in series
    ) else "us-gaap"
    return {
        "ticker": ticker,
        "cik": cik,
        "source": "sec_companyfacts",
        "taxonomy": taxonomy,
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "metrics": metrics,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build fundamental series from SEC XBRL companyfacts.")
    parser.add_argument("--tickers", nargs="*", help="Limit to specific tickers")
    parser.add_argument("--max-age-days", type=float, default=7.0, help="Re-fetch when the accounts were read longer ago than this")
    parser.add_argument("--force", action="store_true", help="Ignore cache age")
    parser.add_argument("--max-per-run", type=int, help=f"Most companies to read (default {MAX_PER_RUN}; no limit with --tickers or --force)")
    args = parser.parse_args()

    FUNDAMENTALS_DIR.mkdir(parents=True, exist_ok=True)
    ciks = resolve_ciks()
    targets = {t: c for t, c in ciks.items() if not args.tickers or t in {x.upper() for x in args.tickers}}

    if not targets:
        print("::error::No company with a CIK to read. Check the portfolio registry and --tickers.")
        return 1

    read_at = {t: load_json(FUNDAMENTALS_DIR / f"{t}.json").get("fetched_at") for t in ciks}
    ages = {t: read_age_days(read_at[t]) for t in targets}
    due = [t for t in targets if args.force or ages[t] is None or ages[t] >= args.max_age_days]
    # Not oldest first: companies that fail every time would collect at the front
    # and trip the failures-in-a-row stop every night.
    random.Random(datetime.now(timezone.utc).date().isoformat()).shuffle(due)
    due.sort(key=lambda t: ages[t] is not None)
    scheduled = not (args.tickers or args.force)
    limit = args.max_per_run
    if limit is None:
        limit = MAX_PER_RUN if scheduled else len(due)
    skipped = len(targets) - len(due)

    fetched = refreshed = failed = failed_refresh = in_a_row = 0
    stopped = None
    started = time.monotonic()
    for ticker in due[:limit]:
        if scheduled and time.monotonic() - started >= READ_BUDGET_S:
            stopped = f"the {READ_BUDGET_S}-second time budget ran out"
        elif scheduled and in_a_row >= MAX_FAILURES_IN_A_ROW:
            stopped = f"{in_a_row} refreshes failed in a row"
        if stopped:
            break
        payload = build_ticker(ticker, targets[ticker])
        time.sleep(REQUEST_DELAY_S)
        if payload is None:
            failed += 1
            # Only companies read before count. The dozen without XBRL come
            # first and fail every night.
            if read_at[ticker]:
                failed_refresh += 1
                in_a_row += 1
            continue
        in_a_row = 0
        (FUNDAMENTALS_DIR / f"{ticker}.json").write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")
        if read_at[ticker]:
            refreshed += 1
        else:
            fetched += 1
        read_at[ticker] = payload["fetched_at"]
    deferred = len(due) - fetched - refreshed - failed
    accounts_date = accounts_read_at(read_at.values())

    covered = sorted(p.stem for p in FUNDAMENTALS_DIR.glob("*.json") if not p.stem.startswith("_"))
    missing = sorted(t for t in ciks if t not in covered)
    index = {
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "accounts_read_at": accounts_date,
        "ticker_count": len(covered),
        "resolvable_ciks": len(ciks),
        "missing_fundamentals": missing,
        "tickers": covered,
    }
    (FUNDAMENTALS_DIR / "_index.json").write_text(json.dumps(index, indent=1) + "\n", encoding="utf-8")
    print(
        f"Fundamentals: {len(covered)} tickers cached "
        f"(new {fetched}, refreshed {refreshed}, fresh-skip {skipped}, "
        f"left for a later run {deferred}, failed {failed}, resolvable CIKs {len(ciks)}); "
        f"accounts read since {accounts_date or 'unknown'}"
    )
    if stopped:
        print(f"::warning::Stopped reading SEC accounts because {stopped}. {deferred} companies wait for the next run.")
    if failed_refresh:
        print(f"::warning::{failed_refresh} of {refreshed + failed_refresh} SEC account refreshes failed. The earlier accounts were kept with their own date.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
