"""One open Cursor pull request per ticker, including dirty and draft ones."""
from __future__ import annotations

import fnmatch
import importlib.util
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "_system/scripts/cursor_pr_slot.py"
NOW = datetime(2026, 12, 27, 16, 0, tzinfo=timezone.utc)

# The six pull requests that held every slot from 2026-12-19.
NOT_RESEARCH = [
    ("cursor/royalty-king-universe-7d65", "Add five Royalty King names missing from the universe"),
    ("cursor/add-shaz-ssi-universe-ed8c", "Add SHAZ (SharonAI Holdings, Nasdaq Class A) to SSI universe"),
    ("cursor/drive-sparse-onboard-manifests-3afb", "Check out onboard status and filing manifests"),
    ("cursor/onboard-ma-compounders-f371", "Onboard the 12 November compounder batch"),
    ("cursor/news-lane-restricted-snapshots-r2-59a2", "Move six restricted insight snapshots"),
    ("cursor/activist-healer-wiring-423e", "Let the supervisor heal a stale activist lane"),
]


def research(number: int, days_open: float) -> dict:
    opened = NOW - timedelta(days=days_open)
    return {"number": number, "headRefName": f"cursor/crm-forecast-{number}", "title": "CRM: falsifier draft",
            "createdAt": opened.strftime("%Y-%m-%dT%H:%M:%SZ")}


def load():
    spec = importlib.util.spec_from_file_location("cursor_pr_slot_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_a_dirty_pr_still_occupies_the_ticker_slot():
    slot = load()
    prs = [
        {"number": 3, "headRefName": "cursor/csco-old-aaaa", "title": "CSCO: falsifier", "mergeable": "CONFLICTING", "mergeStateStatus": "DIRTY"},
        {"number": 4, "headRefName": "cursor/crwd-bbbb", "title": "CRWD: falsifier", "mergeable": "MERGEABLE"},
    ]
    matches = slot.open_prs_for_ticker(prs, "CSCO")
    assert [pr["number"] for pr in matches] == [3]
    assert len(slot.research_prs(prs)) == 2


def test_a_ticker_substring_does_not_steal_another_ticker():
    slot = load()
    prs = [{"number": 9, "headRefName": "cursor/amzn-review-cccc", "title": "AMZN: runway", "mergeable": "MERGEABLE"}]
    assert slot.open_prs_for_ticker(prs, "AM") == []
    assert slot.pr_matches_ticker(prs[0], "AMZN")


def test_duplicates_are_every_other_open_pr_for_the_ticker():
    slot = load()
    prs = [
        {"number": 1, "headRefName": "cursor/asml-old", "title": "ASML: v5", "isDraft": True},
        {"number": 2, "headRefName": "cursor/asml-new", "title": "ASML: v6"},
    ]
    extras = slot.duplicates_of(prs, "ASML", 1)
    assert [pr["number"] for pr in extras] == [2]


def test_code_and_onboarding_prs_do_not_fill_the_research_cap():
    slot = load()
    prs = [{"number": n, "headRefName": head, "title": title} for n, (head, title) in enumerate(NOT_RESEARCH)]
    assert slot.research_prs(prs) == []


def test_research_prs_are_recognised_by_ticker_in_title_and_branch():
    slot = load()
    for head, title in (
        ("cursor/asml-falsifier-draft-aef5", "ASML: owner-earnings falsifier draft rev 47 (fact_ledger)"),
        ("cursor/dva-contract-backfill-5706", "DVA contract backfill: close stale debt blocker, first deep dive"),
        ("cursor/abmd-cvr-contract-backfill-69de", "ABMD.CVR contract backfill: milestone proofs"),
        ("cursor/7176-contract-backfill-b53b", "7176.T: contract backfill"),
        ("cursor/8697t-contract-backfill-7737", "8697.T: contract backfill to decision_grade"),
        ("cursor/brk-forecast-aaaa", "BRK-B: falsifier draft"),
    ):
        assert slot.is_research_pr({"headRefName": head, "title": title}), title
    for head, title in (
        # FIX and CI are both tickers in the universe.
        ("cursor/fix-python-tests-main-6195", "Fix Python tests on main after #1937"),
        ("cursor/narrow-checkout-aaaa", "CI: narrow the drive checkout"),
        ("codex/crm-notes", "CRM: notes"),
    ):
        assert not slot.is_research_pr({"headRefName": head, "title": title}), title


def test_an_ordinary_day_of_backlog_warns_and_does_not_fail(capsys, monkeypatch, tmp_path):
    slot = load()
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    # Four old ones and one from yesterday: a slot was free two days ago.
    prs = [research(n, 30) for n in range(4)] + [research(4, 1)]
    assert slot.report_backlog(prs, "CSCO", 5, NOW) == 0
    assert capsys.readouterr().out.startswith("::warning ")
    assert "No research run for CSCO" in summary.read_text(encoding="utf-8")


def test_a_cap_full_for_three_days_fails(capsys, monkeypatch):
    slot = load()
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    assert slot.report_backlog([research(n, 3) for n in range(5)], "CSCO", 5, NOW) == 1
    out = capsys.readouterr().out
    assert out.startswith("::error ") and "#0, #1, #2, #3, #4" in out


def test_the_dispatcher_reports_a_backlog_and_fetches_what_the_report_needs():
    workflow = yaml.safe_load((ROOT / ".github/workflows/research-agent-dispatch.yml").read_text(encoding="utf-8"))
    script = next(step["run"] for step in workflow["jobs"]["select"]["steps"] if step.get("id") == "select")
    assert "--json number,headRefName,title,createdAt > open_prs.json" in script
    branch = script.split('-ge "${MAX_OPEN_CURSOR_PRS}"')[1].split("\nfi")[0]
    assert 'cursor_pr_slot.py backlog "$TICKER" open_prs.json --cap "$MAX_OPEN_CURSOR_PRS"' in branch
    # The outputs come first, so a failing report cannot leave them unset.
    assert branch.index("skip=true") < branch.index("cursor_pr_slot.py backlog")


def test_the_supervisor_watches_the_job_that_fails():
    config = json.loads((ROOT / "_system/graph/graph_sources.json").read_text(encoding="utf-8"))
    lane = next(lane for lane in config["lanes"] if lane["name"] == "research-queue")
    assert lane["workflow_file"] == "marvin-deep-dive.yml"
    assert fnmatch.fnmatchcase("batch (ASML) / select", lane["job"])
    for other in ("batch-prepare", "batch (ASML) / research", "batch (ASML) / caught-up"):
        assert not fnmatch.fnmatchcase(other, lane["job"])
