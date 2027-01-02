"""Offline unit tests for `build_reverse_split_unified_view.py`."""

from __future__ import annotations

import pytest

from _system.scripts.build_reverse_split_unified_view import (
    compute_monthly_sheet,
    compute_trailing_windows,
)


def test_trailing_windows_emits_partial_only_once_never_duplicated():
    daily = [
        {"day": f"2026-10-{d:02d}", "base": float(d * 10), "stress": float(d * 5)}
        for d in range(1, 13)
    ]
    trades = [
        {"exit": "2026-10-08", "sold": 1000.0, "base": 120.0, "stress": 80.0},
        {"exit": "2026-10-12", "sold": 500.0, "base": 40.0, "stress": 20.0},
    ]
    tw = compute_trailing_windows(daily, trades, "stress")
    assert tw["5"]["status"] == "complete"
    assert tw["5"]["marked_pnl_usd"] == pytest.approx(25.0)
    assert tw["5"]["closed_trades"] == 2
    assert tw["5"]["return_on_sold_pct"] == pytest.approx(6.67, abs=0.01)

    # 12 sessions < 20 -> partial emitted ONCE at 20, and insufficient at 60/120/252!
    assert tw["20"]["status"] == "partial"
    assert tw["20"]["available_sessions"] == 12
    assert tw["60"]["status"] == "insufficient"
    assert "marked_pnl_usd" not in tw["60"]
    assert tw["120"]["status"] == "insufficient"
    assert tw["252"]["status"] == "insufficient"


def test_monthly_sheet_reconciles_year_ytd_to_cumulative_pnl():
    daily = [
        {"day": "2025-11-28", "base": 100.0, "stress": 60.0},
        {"day": "2025-12-31", "base": 250.0, "stress": 140.0},
        {"day": "2026-01-30", "base": 200.0, "stress": 90.0},
        {"day": "2026-02-27", "base": 380.0, "stress": 210.0},
    ]
    sheet = compute_monthly_sheet(daily, "stress")
    by_yr = {r["year"]: r for r in sheet}
    assert by_yr["2025"]["months"][10] == pytest.approx(60.0)
    assert by_yr["2025"]["months"][11] == pytest.approx(80.0)
    assert by_yr["2025"]["ytd"] == pytest.approx(140.0)
    assert by_yr["2026"]["months"][0] == pytest.approx(-50.0)
    assert by_yr["2026"]["months"][1] == pytest.approx(120.0)
    assert by_yr["2026"]["ytd"] == pytest.approx(70.0)
    assert by_yr["2025"]["ytd"] + by_yr["2026"]["ytd"] == pytest.approx(210.0)
