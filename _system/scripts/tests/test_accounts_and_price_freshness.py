"""Freshness must come from dates inside the data, never from a file or build time."""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build_feed_status as feeds
import build_fundamental_series as series
import build_inflections as inflections
from build_irr_readiness import assess_company, build_report, load_daily_prices

AS_OF = date(2026, 12, 26)


def stamp(days_ago: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture
def cache(tmp_path, monkeypatch):
    """Run the builder on a scratch cache. ``ages`` maps ticker to days since its read."""
    monkeypatch.setattr(series, "FUNDAMENTALS_DIR", tmp_path)
    monkeypatch.setattr(series, "REQUEST_DELAY_S", 0)

    def run(ages, *argv, broken=()):
        reads = []
        for ticker, days in ages.items():
            if days is not None:
                (tmp_path / f"{ticker}.json").write_text(
                    json.dumps({"ticker": ticker, "fetched_at": stamp(days), "metrics": {}}), encoding="utf-8")

        def build(ticker, cik):
            reads.append(ticker)
            return None if ticker in broken else {"ticker": ticker, "fetched_at": stamp(0), "metrics": {}}

        monkeypatch.setattr(series, "resolve_ciks", lambda: {t: "1" for t in ages})
        monkeypatch.setattr(series, "build_ticker", build)
        monkeypatch.setattr(sys, "argv", ["build_fundamental_series.py", *argv])
        code = series.main()
        index_path = tmp_path / "_index.json"
        return code, reads, json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else None

    return run


def test_new_file_with_old_accounts_is_read_again(cache):
    # Both files were written just now, as on a fresh checkout.
    code, reads, index = cache({"OLD": 79, "NEW": 2})
    assert (code, reads) == (0, ["OLD"])
    assert series.read_age_days(index["accounts_read_at"]) == pytest.approx(2, abs=0.1)


@pytest.mark.parametrize("fetched_at", [None, "", "not a date", "2999-01-01T00:00:00Z"])
def test_an_untrustworthy_read_date_is_not_fresh(fetched_at):
    assert series.read_age_days(fetched_at) is None


def test_a_backlog_is_spread_over_runs_and_does_not_fail(cache, monkeypatch):
    monkeypatch.setattr(series, "MAX_PER_RUN", 2)
    code, reads, index = cache({"A": 30, "B": 50, "C": 40, "NEVER": None})
    assert (code, len(reads), reads[0]) == (0, 2, "NEVER")
    assert series.read_age_days(index["accounts_read_at"]) >= 30


def test_named_tickers_and_force_are_not_capped(cache, monkeypatch):
    monkeypatch.setattr(series, "MAX_PER_RUN", 1)
    assert len(cache({"A": 30, "B": 50}, "--tickers", "A", "B")[1]) == 2
    assert len(cache({"A": 1, "B": 1}, "--force")[1]) == 2


@pytest.mark.parametrize("days", [8, 79])
def test_a_night_without_the_sec_stops_early_and_only_warns(cache, capsys, days):
    ages = {f"T{i:02}": days for i in range(30)}  # every read fails
    code, reads, index = cache(ages, broken=set(ages))
    out = capsys.readouterr().out
    assert (code, len(reads)) == (0, series.MAX_FAILURES_IN_A_ROW)
    assert "::warning::10 of 10 SEC account refreshes failed" in out
    assert "10 refreshes failed in a row. 20 companies wait for the next run." in out
    assert series.read_age_days(index["accounts_read_at"]) == pytest.approx(days, abs=0.1)


def test_companies_without_xbrl_and_scattered_failures_do_not_stop_the_run(cache):
    never = {f"N{i:02}": None for i in range(14)}
    old = {f"T{i:02}": 8 for i in range(30)}
    broken = set(never) | {t for i, t in enumerate(old) if i % 2}
    code, reads, _ = cache({**never, **old}, broken=broken)
    assert (code, len(reads)) == (0, 44)


def test_companies_that_always_fail_do_not_block_the_others(cache):
    # The ten oldest never answer. Oldest first would stop here every night.
    ages = {f"DEAD{i}": 90 for i in range(10)} | {f"T{i:03}": 8 for i in range(150)}
    _, reads, _ = cache(ages, broken={t for t in ages if t.startswith("DEAD")})
    assert len(reads) == 160


def test_a_slow_sec_runs_out_of_time_and_defers_the_rest(cache, monkeypatch, capsys):
    import time
    from types import SimpleNamespace
    clock = iter(range(0, 10_000, 100))  # every look at the clock is 100 seconds later
    monkeypatch.setattr(series, "time", SimpleNamespace(monotonic=lambda: next(clock), sleep=lambda _: None, time=time.time))
    code, reads, _ = cache({f"T{i}": 30 for i in range(9)})
    assert (code, len(reads)) == (0, 2)
    out = capsys.readouterr().out
    assert "left for a later run 7" in out
    assert "time budget ran out. 7 companies wait for the next run." in out


def test_nothing_to_read_fails_the_run(cache):
    assert cache({})[0] == 1


def test_published_date_follows_most_companies_not_the_newest_or_the_worst():
    old, new = "2026-10-09T00:00:00Z", "2026-12-20T00:00:00Z"
    assert series.accounts_read_at([new] * 9 + [None]) == new
    assert series.accounts_read_at([new] * 8 + [old] * 2) == old
    assert series.accounts_read_at([new] * 8 + [None] * 2) is None
    assert series.accounts_read_at([]) is None


def test_inflections_feed_uses_the_accounts_date(tmp_path):
    spec = next(row for row in feeds.surface_specs() if row["id"] == "inflections")
    assert spec["max_age_hours"] == series.ACCOUNTS_STALE_DAYS * 24
    path = tmp_path / "dashboard/data/kpi_trends.json"
    path.parent.mkdir(parents=True)
    now = datetime(2026, 12, 27, 12, tzinfo=timezone.utc)

    def status(**dates):
        path.write_text(json.dumps({"generated_at": "2026-12-27T11:00:00Z", **dates}), encoding="utf-8")
        return next(r for r in feeds.build_feed_status(tmp_path, now)["surfaces"] if r["id"] == "inflections")["status"]

    assert status(accounts_read_at="2026-10-09T03:29:00Z") == "stale"
    assert status(accounts_read_at="2026-12-20T03:29:00Z") == "fresh"
    assert status() == "stale"
    row = next(r for r in feeds.build_feed_status(tmp_path, now)["surfaces"] if r["id"] == "inflections")
    assert (row["stamp"], row["detail"]) == (None, "Read date not recorded")


def committed_cache(root, reads):
    folder = root / "_system/reference/market-data/fundamentals"
    folder.mkdir(parents=True)
    (root / "_system/portfolio").mkdir(parents=True)
    (root / "_system/portfolio/registry.json").write_text(json.dumps(
        {"holdings": {t: {"download": {"cik": 1}} for t in reads}}), encoding="utf-8")
    # A cached company outside the tracked universe must not move the date.
    for ticker, stamped in {**reads, "UNTRACKED": "2026-07-09T00:00:00Z"}.items():
        (folder / f"{ticker}.json").write_text(json.dumps({"fetched_at": stamped}), encoding="utf-8")
    (folder / "_index.json").write_text(json.dumps({"updated_at": "2026-12-25T00:00:00Z"}), encoding="utf-8")
    return folder


def test_a_file_from_before_the_date_was_recorded_uses_the_cache(tmp_path):
    october = "2026-10-09T03:29:00Z"
    folder = committed_cache(tmp_path, {f"T{i}": october for i in range(4)})
    path = tmp_path / "dashboard/data/kpi_trends.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"generated_at": "2026-12-25T11:56:28Z"}), encoding="utf-8")
    rows = feeds.build_feed_status(tmp_path, datetime(2026, 12, 27, 12, tzinfo=timezone.utc))["surfaces"]
    row = next(r for r in rows if r["id"] == "inflections")
    assert (row["status"], row["stamp"]) == ("stale", october)
    # A cache read after the file was built says nothing about the file.
    assert series.accounts_date_behind({"generated_at": "2026-10-01T00:00:00Z"}, tmp_path) is None
    (folder / "_index.json").write_text(json.dumps({"accounts_read_at": "2026-12-20T00:00:00Z"}), encoding="utf-8")
    assert series.cached_accounts_read_at(tmp_path) == "2026-12-20T00:00:00Z"


@pytest.mark.parametrize("read_at,expected", [(stamp(2), "ok"), (stamp(79), "stale"), (None, "stale")])
def test_insights_source_row_is_not_ok_on_old_or_undated_accounts(read_at, expected):
    from build_insights import fundamentals_status
    assert fundamentals_status(read_at) == expected


def test_inflections_overview_carries_the_accounts_date():
    kpi = {"generated_at": "2026-12-27T00:00:00Z", "accounts_read_at": "2026-10-09T03:29:00Z",
           "by_ticker": {"ABC": {"metrics": []}}}
    overview, *_ = inflections.build_assets(kpi, [{"ticker": "ABC"}], as_of=AS_OF)
    assert overview["accounts_read_at"] == "2026-10-09T03:29:00Z"


USD = {"currency": "USD", "minor_unit_factor": 1}


def daily(price=306.66, as_of="2026-12-24", source="yahoo:TEST"):
    return {"price": price, "as_of": as_of, "source": source}


def requirement(result, name):
    return next(row for row in result["requirements"] if row["id"] == name)


def price_of(daily_price, units=USD, contract=None):
    result = assess_company({"ticker": "TEST", "units": units}, {}, contract or {}, as_of=AS_OF, daily_price=daily_price)
    return requirement(result, "price")


OLD_CONTRACT = {"market": {"price_per_share": 333.2, "price_as_of": "2026-08-28", "price_source": "old close"}}


def test_readiness_uses_the_daily_close_over_an_old_model_price():
    price = price_of(daily(), contract=OLD_CONTRACT)
    assert price["status"] == "ready"
    assert (price["detail"]["price"], price["detail"]["as_of"], price["detail"]["currency"]) == (306.66, "2026-12-24", "USD")
    assert price["source_ref"] == "dashboard/data/technical_signals.json"


@pytest.mark.parametrize("as_of,status", [
    ("2026-12-19", "ready"), ("2026-12-18", "blocked"), ("2026-12-27", "blocked"), (None, "blocked")])
def test_daily_close_is_judged_by_its_own_date(as_of, status):
    assert price_of(daily(as_of=as_of))["status"] == status


def test_missing_daily_record_falls_back_to_the_model_price_and_its_date():
    assert price_of(None)["status"] == "blocked"
    assert price_of(None, contract=OLD_CONTRACT)["detail"]["as_of"] == "2026-08-28"
    recent = {"market": {**OLD_CONTRACT["market"], "price_as_of": "2026-12-23"}}
    assert price_of(None, contract=recent)["status"] == "ready"


@pytest.mark.parametrize("factor", [100, 1])
def test_a_london_close_is_in_pounds_whichever_units_the_row_carries(factor):
    # Nightly intake assesses the row in pence, Power Zone after its forecast put it in pounds.
    london = price_of(daily(10955.0, source="yahoo:LSEG.L"), {"currency": "GBP", "minor_unit_factor": factor})
    assert (london["status"], london["detail"]["price"], london["detail"]["currency"]) == ("ready", 109.55, "GBP")


def test_an_unknown_exchange_suffix_is_refused():
    assert price_of(daily(source="yahoo:TEST.ZZ"))["status"] == "blocked"
    assert price_of(daily(3.08, source="yahoo:TEST.CN"), {"currency": "CAD", "minor_unit_factor": 1})["status"] == "ready"


def test_a_feed_in_another_currency_is_refused():
    assert price_of(daily(4006.0, source="yahoo:TEST.L"), USD)["status"] == "blocked"
    namesake = price_of(daily(4.89), {"currency": "PHP", "minor_unit_factor": 1})
    assert namesake["status"] == "blocked"
    assert namesake["detail"]["units_conflict"] is True


def test_a_new_close_does_not_publish_a_return_calculated_at_an_old_price():
    returns = {"low": 1, "base": 2, "high": 3}
    row = {"ticker": "TEST", "units": USD, "valuation_decision": {"return_publishable": True}}

    def publication(price_as_of):
        contract = {"market": {**OLD_CONTRACT["market"], "price_as_of": price_as_of},
                    "valuation": {"forward_return_status": "available", "forward_return_at_price_pct": returns}}
        return requirement(assess_company(row, {}, contract, as_of=AS_OF, daily_price=daily()), "publication")["status"]

    assert publication("2026-12-23") == "ready"
    assert publication("2026-08-28") == "blocked"


def test_report_reads_the_published_daily_record(tmp_path):
    (tmp_path / "technical_signals.json").write_text(json.dumps({"by_ticker": {
        "HAS": {"as_of": "2026-12-24", "source": "yahoo:HAS", "latest": {"close": 10.5}},
        "EMPTY": {"as_of": "2026-12-24", "source": "yahoo:EMPTY", "latest": {}}}}), encoding="utf-8")
    rows = [{"ticker": t, "units": USD} for t in ("HAS", "EMPTY", "ABSENT")]
    report = build_report(rows, tmp_path, AS_OF, load_daily_prices(tmp_path))
    assert report["summary"]["blocked_requirements"]["price"] == 2
    assert load_daily_prices(tmp_path / "nowhere") == {}
