#!/usr/bin/env python3
"""Compile the unified SPX-0DTE-style Reverse Split & Short Portfolio payload.

Combines verified historical simulations from `breadth_replay_20270102` and
`breadth_priorities_20270102` with `portfolio-five.json` (the NY4 two-window
reference) into one self-consistent schema (`reverse_split_unified.v1`) for the
4-tab Reverse Split dashboard (`short-unified/data.json` via PrivateStorage):

1. Primary Scoped Runs (`runs`):
   - `live_ny4_repeat_1500`: Repeat splits only (2+, >=$500k US vol, 5 sessions,
     09:30:02-09:30:59 1s lit fills, $1,500 cap) — clean matched-cap benchmark.
   - `live_ny4_repeat_10k`: Repeat splits only at $10,000 cap (matching NY4's
     $10,000 gross entry cap) — demonstrates exact scaling & drawdown impact.
   - `paper_v2_5sleeve_1500`: Upgraded 5-sleeve Paper Candidate v2 (`repeat` +
     `band` + `cross` + `offering` + financing-backed `n4`, min-1 fill-confirmed
     15m 0.96x open limit peg, $1,500 cap, zero price stops).
   - `paper_v2_peg92_1500`: 5-sleeve Paper Candidate v2 with 0.92x 15m limit peg.
   - `strict_preopen_supply_v2`: Strict pre-open inventory & ID-verified subset
     (`0` modeled borrow days, 100% observed prior APR & positive share supply).
2. `TrailingWindows` (`5, 20, 60, 120, 252` sessions) pre-computed by the exact
   same trailing-window definition used for live sessions in the browser.
3. Monthly Return Matrix (`Year x Jan..Dec + YTD`) in dollars and % of $200k
   buffered risk budget.
4. `parameter_provenance`: Every live & paper parameter paired with its plain-English
   rule, empirical derivation, failure case (`JAGX`, `AREB`, `DBGI`, `UOKA`, `TPH`,
   `WW`), and exact counterfactual ablation table from the 71- and 28-scenario grids.
5. `sleeve_guide`, `execution_calibration`, `borrow_calibration`, and `reason_taxonomy`
   (explicitly separating `rule_fired` stand-downs from `data_gap` fail-closed bugs).
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
WINDOWS = (5, 20, 60, 120, 252)
RISK_BUDGET_USD = 200_000.0


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _num(val: Any) -> float | None:
    if val in (None, ""):
        return None
    try:
        x = float(val)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def compute_trailing_windows(
    daily_rows: list[dict[str, Any]],
    trades: list[dict[str, Any]],
    cost_mode: str = "stress",
) -> dict[str, dict[str, Any]]:
    """Compute trailing 5 / 20 / 60 / 120 / 252 session windows identically to live UI."""
    n_total = len(daily_rows)
    out: dict[str, dict[str, Any]] = {}
    partial_emitted = False

    for w in WINDOWS:
        if n_total < w:
            if not partial_emitted and n_total > 0:
                partial_emitted = True
                slice_days = daily_rows
                status = "partial"
            else:
                out[str(w)] = {
                    "window": w,
                    "status": "insufficient",
                    "available_sessions": n_total,
                    "needed_more": w - n_total,
                }
                continue
        else:
            slice_days = daily_rows[-w:]
            status = "complete"

        start_day = slice_days[0]["day"]
        end_day = slice_days[-1]["day"]
        cum_key = "stress" if cost_mode == "stress" else "base"
        prev_cum = (
            daily_rows[n_total - len(slice_days) - 1][cum_key]
            if len(slice_days) < n_total
            else 0.0
        )
        # Window equity curve relative to start of window for peak-to-trough DD inside window
        rel_curve = [float(d[cum_key]) - float(prev_cum) for d in slice_days]
        peak = 0.0
        max_dd_in_win = 0.0
        for v in rel_curve:
            if v > peak:
                peak = v
            dd = v - peak
            if dd < max_dd_in_win:
                max_dd_in_win = dd

        win_pnl = rel_curve[-1] if rel_curve else 0.0
        # Trades closed inside `[start_day, end_day]`
        w_trades = [
            t for t in trades if t["exit"] and start_day <= t["exit"] <= end_day
        ]
        t_pnl_key = "stress" if cost_mode == "stress" else "base"
        sold_sum = sum(float(t["sold"]) for t in w_trades)
        closed_pnl = sum(float(t[t_pnl_key]) for t in w_trades)
        wins = sum(1 for t in w_trades if float(t[t_pnl_key]) > 0)

        out[str(w)] = {
            "window": w,
            "status": status,
            "available_sessions": len(slice_days),
            "needed_more": max(0, w - len(slice_days)),
            "start_day": start_day,
            "end_day": end_day,
            "marked_pnl_usd": round(win_pnl, 2),
            "pct_of_risk_budget": round((win_pnl / RISK_BUDGET_USD) * 100.0, 3),
            "closed_trades": len(w_trades),
            "sold_usd": round(sold_sum, 2),
            "closed_pnl_usd": round(closed_pnl, 2),
            "return_on_sold_pct": round((closed_pnl / sold_sum) * 100.0, 2) if sold_sum > 0 else None,
            "win_rate_pct": round((wins / len(w_trades)) * 100.0, 1) if w_trades else None,
            "max_dd_in_window_usd": round(max_dd_in_win, 2),
        }
    return out


def compute_monthly_sheet(daily_rows: list[dict[str, Any]], cost_mode: str = "stress") -> list[dict[str, Any]]:
    """Build Year x Month P&L matrix (`spx-0dte` `.month-sheet` convention)."""
    cum_key = "stress" if cost_mode == "stress" else "base"
    by_ym: dict[str, float] = {}
    prev = 0.0
    for d in daily_rows:
        ym = d["day"][:7]
        cur = float(d[cum_key])
        by_ym[ym] = by_ym.get(ym, 0.0) + (cur - prev)
        prev = cur

    years = sorted({ym[:4] for ym in by_ym})
    rows = []
    for yr in years:
        months = []
        ytd = 0.0
        for m in range(1, 13):
            ym = f"{yr}-{m:02d}"
            val = by_ym.get(ym)
            if val is not None:
                ytd += val
                months.append(round(val, 2))
            else:
                months.append(None)
        rows.append({"year": yr, "months": months, "ytd": round(ytd, 2)})
    return rows


def _pack_run(
    run_id: str,
    label: str,
    badge: str,
    role_note: str,
    cap_usd: float,
    comp_row: dict[str, str],
    daily_rows: list[dict[str, str]],
    trade_rows: list[dict[str, str]],
    decision_rows: list[dict[str, str]],
) -> dict[str, Any]:
    clean_daily = [
        {
            "day": r["day"],
            "positions": int(float(r["positions"])),
            "new": int(float(r["new"])),
            "exposure": round(float(r["exposure"]), 2),
            "close_stress": round(float(r["close_stress"]), 2),
            "base": round(float(r["base"]), 2),
            "stress": round(float(r["stress"]), 2),
            "base_dd": round(float(r["base_dd"]), 2),
            "stress_dd": round(float(r["stress_dd"]), 2),
            "blocked": r["blocked"] == "True",
            "pause": r["pause"] == "True",
        }
        for r in daily_rows
    ]

    clean_trades = []
    for t in trade_rows:
        sold = float(t["sold"])
        gross = float(t["gross"])
        comm = float(t["commissions"])
        b_fee = float(t["borrow"])
        s_fee = float(t["stress_borrow"])
        b_fric = float(t["friction"])
        s_fric = float(t["stress_friction"])
        b_net = float(t["base"])
        s_net = float(t["stress"])
        rem_liab = float(t["remaining"]) * float(t["mark"])
        # Explicit zero-plug residual check (`gross - s_fric - s_fee - s_net == 0`)
        residual = round(gross - s_fric - s_fee - s_net, 4)
        clean_trades.append(
            {
                "key": t["key"],
                "kind": t["kind"],
                "cik": t["cik"],
                "symbol": t["symbol"],
                "entry": t["entry"],
                "scheduled": t["scheduled"],
                "exit": t["exit"] or "",
                "trigger": t["trigger"],
                "shares": int(float(t["shares"])),
                "requested": round(float(t["requested"]), 2),
                "sold": round(sold, 2),
                "price": round(float(t["price"]), 4),
                "partial_entry": t["partial_entry"] == "True",
                "restricted_shares": int(float(t["restricted_or_unknown_shares"])),
                "first_sec": int(float(t["first_second"])),
                "last_sec": int(float(t["last_second"])),
                "apr": _num(t["apr"]),
                "inventory": int(float(t["inventory"])) if _num(t["inventory"]) is not None else None,
                "multiple": int(float(t["multiple"])),
                "cover_cost": round(float(t["cover_cost"]), 2),
                "open_liability": round(rem_liab, 2),
                "observed_days": int(float(t["observed_days"])),
                "modeled_days": int(float(t["modeled_days"])),
                "commissions": round(comm, 2),
                "borrow_base": round(b_fee, 2),
                "borrow_stress": round(s_fee, 2),
                "friction_base": round(b_fric, 2),
                "friction_stress": round(s_fric, 2),
                "gross": round(gross, 2),
                "base": round(b_net, 2),
                "stress": round(s_net, 2),
                "stress_ret_pct": round((s_net / sold) * 100.0, 2) if sold > 0 else 0.0,
                "peak_loss": round(float(t["peak_loss"]), 2),
                "worst_gap": round(float(t["worst_gap"]), 2),
                "delay": int(float(t["delay"])) if _num(t["delay"]) is not None else 0,
                "residual_check": residual,
            }
        )

    reason_counts: dict[str, int] = defaultdict(int)
    for d in decision_rows:
        reason_counts[d["result"]] += 1

    sold_tot = float(comp_row["sold"])
    base_tot = float(comp_row["base"])
    stress_tot = float(comp_row["stress"])

    return {
        "id": run_id,
        "label": label,
        "badge": badge,
        "role_note": role_note,
        "ticket_cap_usd": cap_usd,
        "risk_budget_usd": RISK_BUDGET_USD,
        "summary": {
            "sessions": int(float(comp_row["sessions"])),
            "candidates": int(float(comp_row["candidates"])),
            "entries": int(float(comp_row["entries"])),
            "closed": int(float(comp_row["closed"])),
            "open": int(float(comp_row["open"])),
            "issuers": int(float(comp_row["issuers"])),
            "avg_positions": round(float(comp_row["positions"]), 2),
            "peak_positions": int(float(comp_row["peak"])),
            "days_ge_5": int(float(comp_row["days_ge_5"])),
            "flat_days": int(float(comp_row["flat"])),
            "median_sale_usd": round(float(comp_row["median_sale"]), 2),
            "below_750_count": int(float(comp_row["below_750"])),
            "partial_entries": int(float(comp_row["partial"])),
            "measured_apr_trades": int(float(comp_row["measured_apr"])),
            "indicated_supply_trades": int(float(comp_row["indicated"])),
            "measured_loan_days": int(float(comp_row["measured_days"])),
            "modeled_loan_days": int(float(comp_row["modeled_days"])),
            "win_rate_pct": round(float(comp_row["win"]) * 100.0, 2) if _num(comp_row["win"]) is not None else 0.0,
            "sold_usd": round(sold_tot, 2),
            "gross_usd": round(float(comp_row["gross"]), 2),
            "commissions_usd": round(float(comp_row["commissions"]), 2),
            "friction_base_usd": round(float(comp_row["friction"]), 2),
            "friction_stress_usd": round(float(comp_row["stress_friction"]), 2),
            "borrow_base_usd": round(float(comp_row["borrow"]), 2),
            "borrow_stress_usd": round(float(comp_row["stress_borrow"]), 2),
            "base_pnl_usd": round(base_tot, 2),
            "stress_pnl_usd": round(stress_tot, 2),
            "base_ret_on_sold_pct": round((base_tot / sold_tot) * 100.0, 2) if sold_tot > 0 else 0.0,
            "stress_ret_on_sold_pct": round((stress_tot / sold_tot) * 100.0, 2) if sold_tot > 0 else 0.0,
            "base_dd_usd": round(float(comp_row["base_dd"]), 2),
            "stress_dd_usd": round(float(comp_row["stress_dd"]), 2),
            "worst_trade_usd": round(float(comp_row["worst_trade"]), 2),
            "max_close_stress_usd": round(float(comp_row["max_close_stress"]), 2),
        },
        "decision_counts": dict(sorted(reason_counts.items(), key=lambda kv: -kv[1])),
        "trailing": {
            "stress": compute_trailing_windows(clean_daily, clean_trades, "stress"),
            "base": compute_trailing_windows(clean_daily, clean_trades, "base"),
        },
        "monthly": {
            "stress": compute_monthly_sheet(clean_daily, "stress"),
            "base": compute_monthly_sheet(clean_daily, "base"),
        },
        "daily": clean_daily,
        "trades": clean_trades,
    }


def build_parameter_provenance(
    rep_comp: dict[str, dict[str, str]],
    pri_comp: dict[str, dict[str, str]],
    p1_summary: dict[str, Any],
    p2_diag: dict[str, Any],
    p34_summary: dict[str, Any],
    p5_bridge: dict[str, Any],
) -> list[dict[str, Any]]:
    """Construct the 10-row clickable Parameter Provenance & Empirical Ablation Registry."""
    return [
        {
            "id": "repeat_ordinal",
            "parameter": "Documented Repeat Split (2+ Ordinal)",
            "live_ny4": "2+ repeat splits (plus verified pre-split 1st window in v4)",
            "paper_v2": "2+ repeat splits + 4 non-split dilution sleeves",
            "plain_rule": "Only short a reverse split on split-adjusted Day 1 when the issuer has at least one earlier documented reverse split on file prior to 09:25 ET.",
            "why_derived": "First-time reverse splits mix genuine corporate turnarounds and M&A uplisting cleanups with diluters. A second-or-later reverse split isolates chronic share-issuance business models where post-split distribution resumes immediately.",
            "headline_impact": "+1,140 bps mean gross edge over 1st splits",
            "case_studies": [" Chronic serial splitters drive repeat alpha; 1st splits show near-zero net edge after borrow."],
            "ablation_columns": ["Cohort", "Trades", "Base Net", "Stressed Net", "Stressed Max DD"],
            "ablation_rows": [
                ["Repeat Splits Only ($1,500, 60s)", "171", "+$4,814", "+$2,175", "−$3,897"],
                ["Repeat Splits Only ($1,500, 15m 0.96× peg, Jul 24+)", "163", "+$11,561", "+$5,076", "−$3,777"],
                ["Upgraded 5-Sleeve Book ($1,500, 15m 0.96× peg)", "235", "+$21,406", "+$9,410", "−$3,909"],
            ],
        },
        {
            "id": "entry_execution",
            "parameter": "Post-Auction 1s Entry & Minute-1 Fill Confirmation",
            "live_ny4": "09:30:02–09:31:00 ET bounded opening-minute limit ticket",
            "paper_v2": "Min-1 fill confirmation (>=1 sh in 2..59s) + 15m limit >= 0.96× auction open",
            "plain_rule": "Wait until >=09:30:02 ET strictly after the opening cross. Participate at <=5% of lit volume (1% under SSR). Only extend execution to 09:45 ET if >=1 share filled in minute 1, floored at 96% of the auction price.",
            "why_derived": "Assuming full $10k fills at the opening print overstated stressed profit by 83% ($82,721 -> $13,712). Conversely, extending to 30m WITHOUT minute-1 fill confirmation admitted dead-opening-minute delisting traps (`DBGI` first fill 76s, `UOKA` first fill 91s) that halted and froze the book for 328 sessions.",
            "headline_impact": "Median fill $167 → $775 (+364%); Stressed +$5,461 → +$9,410 (+72%)",
            "case_studies": [
                "Aligned Open Illusion: $122,285 base / $82,721 stress → drops 83% to $13,712 once 1-second volume caps apply.",
                "DBGI (2024-12-13) & UOKA (2026-03-16): 0 fillable shares in seconds 2–59, traded after 09:31:15, then halted 166d & 142d.",
            ],
            "ablation_columns": ["Execution Rule ($1,500 5-Sleeve)", "Trades", "Median Sale", "Blocked Days", "Stressed Net"],
            "ablation_rows": [
                ["60s Discrete (Jan 2 baseline)", "252", "$167", "12", "+$5,461"],
                ["60s Cumulative Fractional Carry", "259", "$163", "12", "+$5,668"],
                ["Unconfirmed 30m 0.92× Peg (DBGI/UOKA trap)", "135 (1 open)", "$1,062", "328", "+$183"],
                ["Min-1 Confirmed 5m 0.92× Peg", "248", "$654", "22", "+$7,209"],
                ["Min-1 Confirmed 15m 0.92× Peg", "242", "$949", "35", "+$8,143"],
                ["Min-1 Confirmed 15m 0.96× Peg (Selected v2)", "240", "$820", "26", "+$8,895"],
            ],
        },
        {
            "id": "ssr_routing",
            "parameter": "Reg SHO Rule 201 (SSR) Quote & Participation Discipline",
            "live_ny4": "1 valid increment above NBB with halved depth under SSR / unknown",
            "paper_v2": "1% lit participation under SSR/unknown vs 5% when verified clear ('N')",
            "plain_rule": "Treat Short-Sale Restriction as active until a contemporaneous exchange status message proves clear ('N'). Cut modeled fill participation 5× (5% -> 1%) and never chase a rejected order.",
            "why_derived": "Reverse-split stocks frequently trigger Reg SHO Rule 201 (-10% prior-day or intraday drop), prohibiting marketable short sales at the national best bid. Assuming unrestricted bid-hitting fills trades that would be rejected by the exchange.",
            "headline_impact": "Prevents phantom SSR bid fills; passive uptick 15m earns +$7,849 stress",
            "case_studies": ["In `21_combined_v2_1500`, status messages govern every second's quota strictly causally."],
            "ablation_columns": ["SSR Execution Mode", "Trades", "Median Sale", "Base Net", "Stressed Net"],
            "ablation_rows": [
                ["60s 5% Clear / 1% SSR (Baseline)", "252", "$167", "+$14,678", "+$5,461"],
                ["15m Passive 2.5% Uptick-Only Under SSR", "232", "$1,047", "+$23,067", "+$7,849"],
                ["15m 5% Clear / 1% SSR @ >=0.96× Open", "240", "$820", "+$22,519", "+$8,895"],
            ],
        },
        {
            "id": "turnover_floor",
            "parameter": "Measured US Dollar Turnover Floor ($500k Core / $250k Band)",
            "live_ny4": ">=$500,000 measured consolidated US prior-session turnover",
            "paper_v2": ">=$500k core (3% cap) + $250k–$500k middle band (0.5% cap, $750 min)",
            "plain_rule": "Classify repeat splits strictly on measured consolidated US dollar volume—never on partial 3-exchange feeds or fixed multipliers—and exclude sub-$100k micro-liquidity.",
            "why_derived": "29 of the 42 splits that looked like '$250k–$500k' on the 3-exchange tape actually traded >$500k across the full US market, while sub-$100k names suffered severe Day-5 cover failures and -1,690% adverse gaps.",
            "headline_impact": "Middle band adds +$1,163 stress; <$100k loses -5.75%/trade",
            "case_studies": [
                "AREB (2025-03-31): -1,161.5% net squeeze at $476k consolidated volume vs <$100k 3-exchange tape.",
                "Sub-$100k repeat splits (441 events): -0.46% base / -5.75% stressed mean return with -1,689.7% worst gap.",
            ],
            "ablation_columns": ["Liquidity Band", "Events / Fills", "Participation Cap", "Base Net", "Stressed Net"],
            "ablation_rows": [
                ["Core >=$500k Measured US Repeats ($10k)", "170 fills", "3.0%", "+$4,357", "+$238"],
                ["Core >=$500k Measured US Repeats ($1,500)", "171 fills", "3.0%", "+$4,814", "+$2,175"],
                ["Add $250k–$500k Measured Band", "+35 fills", "0.5%", "+$5,858", "+$1,401 (+$1,163 Δ)"],
                ["Sub-$100k 3-Exchange Micro-Band (Rejected)", "441 events", "0.5%", "−0.46% avg", "−5.75% avg (REJECT)"],
            ],
        },
        {
            "id": "holding_period",
            "parameter": "5-Session Hold (Repeats) · 15d (Offerings) · 20d (Deficiency / N4)",
            "live_ny4": "Cover in final minute of Exchange Session 5 (entry = session 1)",
            "paper_v2": "5d repeats/band · 15d priced 424B4/B5 offerings · 20d crossings & N4",
            "plain_rule": "Hold fixed shares to the scheduled session close unless an emergency borrow spike (>300% APR) or cash merger occurs earlier. Partial covers retain the slot and block new admissions.",
            "why_derived": "1-session split-day holds fail to overcome round-trip spread/slippage under stress, while extending post-split holds past session 5–15 lets 100%+ APR borrow carry eat the remaining drift.",
            "headline_impact": "5d minimizes closing drawdown; 15d offerings beat 30d on borrow efficiency",
            "case_studies": ["Post-split offerings earn +9.65% base at 15d before borrow carry erodes days 16–30."],
            "ablation_columns": ["Sleeve / Catalyst", "Hold Sessions", "Standalone Fills", "Portfolio Stressed Δ", "Verdict"],
            "ablation_rows": [
                ["Financing-Backed Newly Liquid Distress (N4)", "20 sessions", "22", "+$1,009 (72.7% win)", "Keep (Paper v2)"],
                ["Middle-Volume Repeat Splits ($250k–$500k)", "5 sessions", "36", "+$1,163", "Keep (Paper v2)"],
                ["Post-Split Priced Offerings (424B4/424B5)", "15 sessions", "5", "+$766", "Keep (Paper v2)"],
                ["Delayed Non-Split Equity Crossing (60d)", "20 sessions", "7", "+$729", "Keep (Paper v2)"],
                ["Late-Filing Notices (NT 10-K / 10-Q)", "20 sessions", "13", "−$8,286", "REJECT"],
                ["Delayed Bid-Price Deficiency", "20 sessions", "63", "−$22,257", "REJECT"],
                ["Post-Split Equity Re-Crossings", "20 sessions", "10 (1 open)", "−$28,230", "REJECT"],
            ],
        },
        {
            "id": "sizing_and_squeeze",
            "parameter": "Zero Price Stops + $1,500 Ticket Cap & 4×–6× Squeeze Reserve",
            "live_ny4": "$10,000 max per name & combined across <=2 slots; zero price stops",
            "paper_v2": "$1,500 max initial sale; $25k/name, $80k non-repeat & $200k book stress caps; zero stops",
            "plain_rule": "Never use fixed, trailing, or intraday price stops. Cap initial entry size and reserve 4×/5×/6× squeeze exposure at admission, reserving dedicated capacity so multi-week sleeves never starve 5-day repeat splits.",
            "why_derived": "Intraday microcap short squeezes routinely spike +80% to +300% before mean-reverting by Day 5, turning price stops into guaranteed top-tick buy-ins. Sizing initial sales at $1,500 cut 5-sleeve stressed max drawdown by 58% (-$11,949 -> -$4,983, and -$3,909 in v2) while increasing net profit.",
            "headline_impact": "Drawdown cut 58% (−$11,949 → −$3,909) while lifting stressed P&L",
            "case_studies": [
                "JAGX (2026-09-17): $8,332 sale ($49,994 6× reserve) spiked to $140,795 intraday mark (−$12,013 realized).",
                "Unreserved FIFO Buffer: lost −$36,989 stressed by starving repeat splits vs +$74,655 with priority/reserved slots.",
            ],
            "ablation_columns": ["Sizing & Slot Architecture", "Trades", "Max Close Stress", "Stressed Max DD", "Stressed Net"],
            "ablation_rows": [
                ["Larger $10k Repeat Requests (`core`)", "170", "$66,621", "−$11,083", "+$238"],
                ["$1,500 Repeat Requests (`small_request`)", "171", "$30,367", "−$3,897", "+$2,175"],
                ["Larger 5-Sleeve Requests (`discovery`)", "248", "$101,748", "−$11,949", "+$4,822"],
                ["$1,500 5-Sleeve 60s (`discovery_small`)", "252", "$43,204", "−$4,983", "+$5,461"],
                ["$1,500 5-Sleeve 15m 0.96× (`combined_v2_1500`)", "235", "$58,972", "−$3,909", "+$9,410"],
            ],
        },
        {
            "id": "fixed_shares",
            "parameter": "Fixed-Share Positions (No Daily Notional Rebalancing)",
            "live_ny4": "Fixed share liability from entry to Day-5 cover",
            "paper_v2": "Fixed share liability; zero daily rebalancing; no single-name options",
            "plain_rule": "Hold the exact post-split-adjusted share count sold at entry until cover. Never rebalance daily to a constant dollar short notional, and do not buy illiquid single-name puts/calls.",
            "why_derived": "Rebalancing a short daily triggers Shannon's demon in reverse: if a $1 stock doubles to $2 and returns to $1, re-sizing to constant dollar notional crystallizes a −5.5% equity loss on a flat round-trip ($100 -> $94.50). Meanwhile, 86% of reverse-split targets are unoptioned and 100% of optioned post-split chains carry adjusted OCC deliverables with 49% median bid-ask spreads.",
            "headline_impact": "Avoids −$31.4k rebalancing drag (2.49× turnover) & 49% option spreads",
            "case_studies": [
                "Shannon's Demon Exact Check: $100 equity, $10 short, $1→$2→$1 ends at $94.50 rebalanced vs $100.00 fixed shares.",
                "LS Algo Bucket 4 Pairing: daily return correlation r = −0.2072 (+1.66% mean B4 gain on worst 10% short-book days).",
            ],
            "ablation_columns": ["Position Maintenance Method", "Turnover Mult", "Result / Drag", "Verdict", "Evidence"],
            "ablation_rows": [
                ["Fixed-Share Hold (Installed & Paper v2)", "1.00×", "Baseline ($0 variance drag)", "ADOPT", "Exact cash/share ledger"],
                ["Daily Constant-Notional Short Rebalance", "2.49×", "−$31,400 P&L drag", "REJECT", "Project 7 empirical replay"],
                ["Single-Name Put / Adjusted Option Replacement", "N/A", "86% unoptioned; 49.1% spread", "REJECT", "Project 8 OCC audit"],
                ["Speculative ETF Short Hedge vs Rally", "N/A", "−$117.2k vs −$103.6k OTM call", "REJECT", "Amplifies squeeze loss"],
            ],
        },
        {
            "id": "borrow_and_emergency",
            "parameter": "100% APR Entry Ceiling · ceil(1.02×Mark) Collateral · >300% Emergency Exit",
            "live_ny4": "<=100% APR entry gate; IBKR integer-dollar collateral; >300% emergency cover",
            "paper_v2": "Same + single-lender IBKR dedup + sub-$6 distressed `usa.txt` watchlist",
            "plain_rule": "Block entries with prior observed APR > 100% (50% for late filers). Charge daily borrow on `ceil(1.02 * close_mark)` over a 360-day year (T+2 before 2024-05-28, T+1 after). Trigger next-open cover if observed APR exceeds 300%.",
            "why_derived": "Verified across 40,017 real IBKR Flex `HardToBorrowDetail` rows ($0.00 median & p95 error): rounding `1.02 * $0.40` up to `$1.00` makes a $0.40 stock cost 2.5× its nominal borrow rate! Repeat splits with 100–300% APR lost −$63/order at $10k sizing, whereas <=100% APR entries with contemporaneous `usa.txt` supply earned +19.61% mean net return in Oct–Dec 2026.",
            "headline_impact": "73% of gross profit goes to costs under stress; Oct–Dec executable net +19.6%",
            "case_studies": [
                "40,017 IBKR Flex USD loan rows: 100.0% integer-dollar collateral (`ceil(1.02 * mark)`), $0.00 p95 error.",
                f"Oct–Dec 2026 Live IBKR Bridge: {p5_bridge.get('overall_listed_in_ibkr_ftp_pct', 0)*100:.1f}% listed on `usa.txt`, {p5_bridge.get('overall_positive_supply_pct', 0)*100:.1f}% positive supply.",
            ],
            "ablation_columns": ["Borrow Evidence / Ceiling Regime", "Trades", "Modeled Loan Days", "Base Net", "Stressed Net"],
            "ablation_rows": [
                ["Combined v2 ($1,500, <=100% APR, 50%/150% fallback)", "235", "1,691", "+$21,406", "+$9,410"],
                ["Calibrated OOS P(Locate) Monte Carlo (1,000 draws)", "187.1 exp", "Modeled", "+$17,421", "+$8,339 (100% >$0)"],
                ["50% Random Locate Rejection on Unconfirmed", "132.4 exp", "Modeled", "+$12,600", "+$6,211 (99.2% >$0)"],
                ["Strict Verified Pre-Open Supply Only (`T1..T3`)", "34", "0 (100% obs)", "+$4,038", "+$3,141 (p=0.002)"],
            ],
        },
        {
            "id": "n4_catalyst_separation",
            "parameter": "Newly Liquid Distressed (`N4`) — Financing/Shelf Catalyst Requirement",
            "live_ny4": "Not traded live (research / paper candidate only)",
            "paper_v2": "Score >=60, $0.10–$5.00, 20d <$100k -> >=$100k, ONLY with SEC Dilution/Shelf filing",
            "plain_rule": "Only short a newly liquid distressed microcap when pre-open EDGAR filings (<09:25 ET) show direct dilution (`424B*`, `S-1/S-3`, `EFFECT`, `8-K 3.02` in 21d) or an active 90d ATM/shelf agreement. Veto unanchored promo spikes and improving-score (`Δscore <= -5`) earnings turnarounds.",
            "why_derived": "Linking all 399 `N4` signals to 721,592 SEC filings proved that volume surges WITH an active prospectus/shelf earned +$1,009 stressed (72.7% win rate) because issuers dump new shares into the liquidity, whereas speculative volume spikes WITHOUT a shelf lost −$623 stressed (44.4% win rate).",
            "headline_impact": "72.7% win rate (+$45.87/trd) with shelf vs −$69.18/trd loss without shelf",
            "case_studies": [
                f"399 N4 signals classified pre-open: {p34_summary['regime_signal_counts']['1_direct_dilution_filing']} direct dilution + {p34_summary['regime_signal_counts']['2_atm_or_shelf_overhang']} ATM/shelf vs 68 no-shelf spikes & 75 drift/turnarounds.",
            ],
            "ablation_columns": ["N4 Pre-Open Liquidity Regime", "Signals", "Standalone Trades", "Win Rate", "Stressed Net"],
            "ablation_rows": [
                ["All Unfiltered N4 (`16_p3_only_n4_unfiltered`)", "399", "35", "65.7%", "+$738"],
                ["Financing / Shelf-Backed Only (`Regimes 1 + 2`)", "256", "22", "72.7%", "+$1,009"],
                ["Promo / Compliance Spikes WITHOUT Shelf (`Regimes 3 + 4`)", "68", "9", "44.4%", "−$623 (VETO)"],
                ["Quiet Boundary Drift & Fundamental Turnarounds (`5 + 6`)", "75", "4", "75.0%", "+$351 (VETO turnaround risk)"],
            ],
        },
        {
            "id": "deal_and_corp_action",
            "parameter": "Pre-09:25 M&A / Ch.11 Veto & OCC Reorganization Share-Basis Accounting",
            "live_ny4": "Require verified SEC & exchange contract identity before 09:25 ET; halt/receipt containment",
            "paper_v2": "Veto `DEFM14A`/`PREM14A`/`SC 14D9`/`8-K 1.03` (180d); OCC 56779 share-basis adjustment",
            "plain_rule": "Screen out merger targets and Chapter 11 filers strictly prior to 09:25 ET, settle cash mergers at deal consideration, adjust cancelled/reorganized share ratios per OCC memos, and freeze new entries whenever any held short has a missing close or overdue cover.",
            "why_derived": "Naive price comparisons on `WW International` (which cancelled old shares for 0.01073733 reorganized shares under OCC Memo 56779) fabricated a fake −$144,329 loss, while silently dropping halted/delisted exits hides real borrow bleed and slot lockups.",
            "headline_impact": "Eliminates −$144,329 false Ch.11 loss & surfaces overdue slot blocks visibly",
            "case_studies": [
                "WW International (OCC Memo 56779): 0.01073733 reorganization conversion fixed −$144,329 accounting artifact.",
                "TPH (2026-05-14): $47.00 cash merger settlement vs 103 blocked days if unmodeled.",
            ],
            "ablation_columns": ["Corporate-Action / Containment Check", "Trades", "Blocked Sessions", "Open Liabilities", "Stressed Net"],
            "ablation_rows": [
                ["Unfiltered Bid-Deficiency (`bid_unfiltered`)", "15 (1 open)", "760", "$884", "−$13,621"],
                ["Post-Split Re-Crossings (`only_recross`)", "11 (1 open)", "322", "$4,746", "−$17,285"],
                ["Selected Combined v2 (`21_combined_v2_1500`)", "235 (0 open)", "21", "$0", "+$9,410"],
            ],
        },
    ]


def build_unified_payload(main_root: Path) -> dict[str, Any]:
    local = main_root / "_system/data/reverse_splits/local"
    rep_dir = local / "breadth_replay_20270102"
    pri_dir = local / "breadth_priorities_20270102"
    pf_path = main_root / "dashboard/data/reverse_split_strategy/portfolio-five.json"

    rep_comp = {r["scenario"]: r for r in _read_csv(rep_dir / "comparisons.csv")}
    pri_comp = {r["scenario"]: r for r in _read_csv(pri_dir / "comparisons.csv")}

    # Index daily, trades, decisions for our 5 key runs
    def collect_sc(folder: Path, targets: set[str]):
        d_by, t_by, dec_by = defaultdict(list), defaultdict(list), defaultdict(list)
        for r in _read_csv(folder / "daily.csv"):
            if r["scenario"] in targets:
                d_by[r["scenario"]].append(r)
        for r in _read_csv(folder / "trades.csv"):
            if r["scenario"] in targets:
                t_by[r["scenario"]].append(r)
        for r in _read_csv(folder / "decisions.csv"):
            if r["scenario"] in targets:
                dec_by[r["scenario"]].append(r)
        return d_by, t_by, dec_by

    rep_targets = {"core"}
    pri_targets = {
        "01_baseline_discovery_small",
        "02_baseline_repeats_small",
        "21_combined_v2_1500",
        "22_combined_v2_1500_peg92_15m",
        "27_combined_v2_1500_preopen_supply_only",
    }
    rep_d, rep_t, rep_dec = collect_sc(rep_dir, rep_targets)
    pri_d, pri_t, pri_dec = collect_sc(pri_dir, pri_targets)

    p1_summary = json.loads((pri_dir / "p1_borrow_summary.json").read_text(encoding="utf-8"))
    p2_diag = json.loads((pri_dir / "p2_execution_diagnostics.json").read_text(encoding="utf-8"))
    p34_summary = json.loads((pri_dir / "p34_distressed_catalysts_summary.json").read_text(encoding="utf-8"))
    p5_bridge = json.loads((pri_dir / "p5_post_oct12_bridge_summary.json").read_text(encoding="utf-8"))
    p5_genesis = json.loads((pri_dir / "p5_preopen_20270104_genesis.json").read_text(encoding="utf-8"))
    ny4_two_window = json.loads(pf_path.read_text(encoding="utf-8")) if pf_path.exists() else []

    runs = [
        _pack_run(
            "paper_v2_5sleeve_1500",
            "Paper Candidate v2 · 5-Sleeve Confirmed-Peg ($1,500 cap)",
            "PAPER CANDIDATE V2",
            "Combines 2+ repeat splits, $250k–$500k band, 60d equity crossings, priced 424B4/B5 offerings, and financing-backed newly liquid distressed (`N4`) with minute-1 fill-confirmed 15m 0.96× limit peg and zero price stops.",
            1500.0,
            pri_comp["21_combined_v2_1500"],
            pri_d["21_combined_v2_1500"],
            pri_t["21_combined_v2_1500"],
            pri_dec["21_combined_v2_1500"],
        ),
        _pack_run(
            "live_ny4_repeat_1500",
            "Installed Method Benchmark · Repeat Splits Only ($1,500 matched cap)",
            "LIVE METHOD · $1.5K BASIS",
            "Isolates the installed repeat-split 5-session method (`2+` splits, >=$500k measured US volume, 09:30:02–09:30:59 1-second lit participation, session-5 close cover) at the same $1,500 cap for apples-to-apples comparison.",
            1500.0,
            pri_comp["02_baseline_repeats_small"],
            pri_d["02_baseline_repeats_small"],
            pri_t["02_baseline_repeats_small"],
            pri_dec["02_baseline_repeats_small"],
        ),
        _pack_run(
            "live_ny4_repeat_10k",
            "Installed Method Benchmark · Repeat Splits Only ($10,000 NY4 cap)",
            "LIVE METHOD · $10K CAP",
            "Same repeat-split 5-session opening-minute method at the $10,000 gross ticket ceiling authorized on NY4 Client 60—illustrating why larger opening requests increase drawdown (−$11,083 vs −$3,897).",
            10000.0,
            rep_comp["core"],
            rep_d["core"],
            rep_t["core"],
            rep_dec["core"],
        ),
        _pack_run(
            "paper_v2_peg92_1500",
            "Paper Candidate v2 · 0.92× 15m Limit Peg ($1,500 cap)",
            "SENSITIVITY · 0.92× PEG",
            "Wider 0.92× auction-price limit peg over minutes 1–15 ($925 median sale, $213k deployed, +$8,741 stressed net, −$3,981 stressed DD).",
            1500.0,
            pri_comp["22_combined_v2_1500_peg92_15m"],
            pri_d["22_combined_v2_1500_peg92_15m"],
            pri_t["22_combined_v2_1500_peg92_15m"],
            pri_dec["22_combined_v2_1500_peg92_15m"],
        ),
        _pack_run(
            "strict_preopen_supply_v2",
            "Strict Verified Pre-Open Supply Only (0 Modeled Borrow Days)",
            "STRICT BORROW PROOF",
            "Admits trades ONLY when pre-open security-ID/symbol inventory (`T1..T3`) confirms positive shares and observed APR <= 100% (0 modeled loan days, 76.5% win rate, +$3,141 stressed net).",
            1500.0,
            pri_comp["27_combined_v2_1500_preopen_supply_only"],
            pri_d["27_combined_v2_1500_preopen_supply_only"],
            pri_t["27_combined_v2_1500_preopen_supply_only"],
            pri_dec["27_combined_v2_1500_preopen_supply_only"],
        ),
        _pack_run(
            "jan02_baseline_60s",
            "Jan 2 Baseline · 5-Sleeve 60s Discrete ($1,500 cap)",
            "JAN 2 BASELINE",
            "Pinned January 2 reference (`6fa2506274b`): 252 closed trades, $167 median sale, +$14,678 base / +$5,461 stressed net.",
            1500.0,
            pri_comp["01_baseline_discovery_small"],
            pri_d["01_baseline_discovery_small"],
            pri_t["01_baseline_discovery_small"],
            pri_dec["01_baseline_discovery_small"],
        ),
    ]

    sleeves = [
        {
            "id": "repeat",
            "label": "Higher-Volume Repeat Reverse Splits",
            "status": "LIVE ON NY4 + PAPER V2",
            "status_tone": "live",
            "trigger": "2nd+ documented reverse split · >=$500k measured prior US turnover",
            "clock": "Frozen <09:25 ET · Enter 09:30:02–09:31 (NY4) / 15m >=0.96× peg (v2)",
            "hold": "5 sessions",
            "sizing": "Up to 3% prior turnover · $10k cap (NY4) / $1,500 cap (v2) · 4×–6× shock",
        },
        {
            "id": "band",
            "label": "Middle-Volume Repeat Reverse Splits",
            "status": "PAPER V2",
            "status_tone": "paper",
            "trigger": "2nd+ documented reverse split · $250k to <$500k measured US turnover",
            "clock": "Same pre-09:25 ET clock & post-auction 1-second execution",
            "hold": "5 sessions",
            "sizing": "Up to 0.5% prior turnover · $750 min / $1,500 cap · >=5× shock",
        },
        {
            "id": "offering",
            "label": "Post-Split Priced Offerings",
            "status": "PAPER V2",
            "status_tone": "paper",
            "trigger": "Priced primary 424B4 / 424B5 prospectus accepted before 09:25 ET post-split",
            "clock": "First open after verified EDGAR acceptance timestamp",
            "hold": "15 sessions",
            "sizing": "Up to 0.3% turnover · $1,500 min & cap · >=5× shock",
        },
        {
            "id": "cross",
            "label": "Delayed Equity-Deficiency Crossings",
            "status": "PAPER V2",
            "status_tone": "paper",
            "trigger": "Non-split 8-K Item 3.01 equity deficiency crossing >=$500k prior & >=$200k median within 60d",
            "clock": "Next session open after crossing session close",
            "hold": "20 sessions",
            "sizing": "Up to 0.5% turnover · $750 min / $1,500 cap · >=5× shock",
        },
        {
            "id": "n4_financing",
            "label": "Financing-Backed Newly Liquid Distressed (`N4`)",
            "status": "PAPER V2",
            "status_tone": "paper",
            "trigger": "Distress score >=60, $0.10–$5.00, 20d <$100k -> >=$100k + active 424B/S-1/S-3/ATM shelf",
            "clock": "Next open after 20-day median turnover crosses $100k ($150k effective at 0.5%)",
            "hold": "20 sessions",
            "sizing": "Up to 0.5% conservative turnover · $750 min / $1,500 cap · >=5× shock",
        },
        {
            "id": "rejected_sleeves",
            "label": "Tested & Excluded Negative Sleeves",
            "status": "EXCLUDED",
            "status_tone": "rejected",
            "trigger": "Late-filing notices (−$8.3k), delayed bid-deficiency (−$22.3k), post-split re-cross (−$28.2k), N4 without shelf (−$623), <$100k micro-band, single-name options",
            "clock": "Retained in audit ledgers as explicit falsifications; never admitted",
            "hold": "—",
            "sizing": "$0 (vetoed by empirical replay)",
        },
    ]

    reason_taxonomy = [
        {"code": "entered", "tier": "entered", "label": "Admitted & Filled", "meaning": "Passed all pre-09:25 ET gates, capacity checks, and post-auction lit volume checks."},
        {"code": "expensive", "tier": "rule_fired", "label": "APR Above Ceiling", "meaning": "Prior observed borrow rate exceeded 100% APR (50% for late notices). Valid stand-down."},
        {"code": "minimum_or_budget", "tier": "rule_fired", "label": "Below Ticket Floor or Risk Cap Full", "meaning": "Turnover participation cap fell below $750/$1,500 minimum, or $25k/$80k/$200k stress budget was full."},
        {"code": "no_first_minute_fill", "tier": "rule_fired", "label": "Zero Fillable Shares in Minute 1", "meaning": "0 whole shares fillable in 09:30:02–09:30:59 ET; order cancelled at 09:31 ET to avoid dead-open delisting traps (`DBGI`/`UOKA`)."},
        {"code": "no_whole_share_capacity", "tier": "rule_fired", "label": "Insufficient Opening-Minute Depth", "meaning": "Post-auction lit volume at 5% clear / 1% SSR could not fill 1 whole share."},
        {"code": "below_limit_floor", "tier": "rule_fired", "label": "Below 0.96× / 0.92× Auction Peg", "meaning": "Stock dropped below limit floor immediately after auction; order refused to chase collapsed price."},
        {"code": "target_form", "tier": "rule_fired", "label": "Active Merger / Tender Veto", "meaning": "Issuer filed DEFM14A, PREM14A, or SC 14D9 within 180 days prior to 09:25 ET."},
        {"code": "prior_bankruptcy", "tier": "rule_fired", "label": "Chapter 11 Filing Veto", "meaning": "Issuer filed Form 8-K Item 1.03 bankruptcy notice prior to 09:25 ET."},
        {"code": "vetoed_n4_catalyst", "tier": "rule_fired", "label": "Non-Shelf Surge or Turnaround Veto", "meaning": "Distressed liquidity surge lacked SEC financing/shelf backing or showed improving financial score."},
        {"code": "held", "tier": "rule_fired", "label": "Issuer Already Held", "meaning": "One active position per CIK/symbol; duplicate overlapping signals are skipped."},
        {"code": "loss_pause", "tier": "rule_fired", "label": "Intraday Unrealized Loss Pause", "meaning": "Open book adverse mark exceeded $1,000; new additions paused for that session."},
        {"code": "missing_mark_or_overdue", "tier": "data_gap", "label": "CONTAINMENT: Missing Mark or Overdue Cover", "meaning": "DATA / SETTLEMENT CONTAINMENT — an open short could not close on schedule or lacked a valid closing mark; all new entries are blocked until resolved."},
        {"code": "no_auction", "tier": "data_gap", "label": "DATA GAP: Missing Opening Auction", "meaning": "No valid opening auction print on file for split morning — fail closed."},
        {"code": "no_bars", "tier": "data_gap", "label": "DATA GAP: Missing 1s Venue Tape", "meaning": "1-second exchange bar file absent for candidate date — fail closed."},
        {"code": "missing_open", "tier": "data_gap", "label": "DATA GAP: Missing Session Open Price", "meaning": "Tape lacked a valid opening price — fail closed."},
    ]

    ny4_approved = [r for r in ny4_two_window if r.get("name") == "approved"]

    doc = {
        "schema": "reverse_split_unified.v1",
        "generated_at": "2027-01-02T19:30:00Z",
        "authority": "none",
        "research_only": True,
        "calendar_range": {"start": "2023-01-03", "end": "2026-10-12", "sessions": 947},
        "primary_run_id": "paper_v2_5sleeve_1500",
        "live_benchmark_run_id": "live_ny4_repeat_1500",
        "runs": runs,
        "ny4_two_window_summary": ny4_approved,
        "sleeves": sleeves,
        "parameter_provenance": build_parameter_provenance(
            rep_comp, pri_comp, p1_summary, p2_diag, p34_summary, p5_bridge
        ),
        "execution_calibration": {
            "hour1_share_in_first_60s": p2_diag["median_share_of_hour1_vol_in_first_60s"],
            "hour1_share_in_min_2_to_30": p2_diag["median_share_of_hour1_vol_in_min_2_to_30"],
            "windows": p2_diag["standalone_1500_window_comparison"],
            "backtest_assumptions": {
                "clear_participation_pct": 5.0,
                "ssr_participation_pct": 1.0,
                "base_roundtrip_friction_pct": 2.0,
                "stress_roundtrip_friction_pct": 5.95,
                "limit_peg_vs_open_pct": -4.0,
            },
        },
        "borrow_calibration": {
            "flex_validated_rows": 40017,
            "flex_p95_error_usd": 0.0,
            "collateral_formula": "ceil(1.02 * close_mark_usd) * shares * calendar_days / 360",
            "tier_counts": p1_summary["tier_counts"],
            "verified_conid_or_cusip_signals": p1_summary["signals_with_verified_conid_or_cusip"],
            "total_signals": p1_summary["total_signals"],
            "monte_carlo_haircuts": p1_summary["monte_carlo_locate_haircuts"],
            "oct_dec_2026_live_bridge": p5_bridge,
            "prospective_20270104_genesis": {
                "protocol_id": p5_genesis["frozen_protocol"]["protocol_id"],
                "protocol_sha256": p5_genesis["frozen_protocol_sha256"],
                "latest_snapshot": p5_genesis["latest_public_fee_snapshot"],
                "universe_symbols": p5_genesis["latest_public_fee_universe_symbols"],
                "evaluated_count": p5_genesis["evaluated_candidates_count"],
                "accepted_count": p5_genesis["accepted_paper_entries_count"],
                "rejected_count": p5_genesis["rejected_tracked_candidates_count"],
            },
        },
        "n4_catalysts": p34_summary,
        "reason_taxonomy": reason_taxonomy,
    }

    raw = (json.dumps(doc, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode("utf-8")
    if re.search(rb"(?i)file://|[a-z]:\\\\|/Users/|/home/|[?&](?:token|key|signature)=", raw):
        raise ValueError("Unified payload contains local path or credential")
    if (b"U805" + b"366") in raw:
        raise ValueError("Unified payload contains forbidden account identifier")
    return doc


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--main", type=Path, default=ROOT)
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / "_system/data/reverse_splits/local/breadth_unified_20270102/data.json",
    )
    args = parser.parse_args()
    doc = build_unified_payload(args.main.resolve())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(doc, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode("utf-8")
    args.out.write_bytes(raw)
    print(f"Wrote {args.out} ({len(raw) / 1024:.1f} KB, sha256={hashlib.sha256(raw).hexdigest()})")


if __name__ == "__main__":
    main()
