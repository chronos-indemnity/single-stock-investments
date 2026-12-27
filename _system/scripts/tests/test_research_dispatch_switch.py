"""RESEARCH_DISPATCH_ENABLED=false stops every paid research dispatch."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

WORKFLOWS = Path(__file__).resolve().parents[3] / ".github/workflows"
VARIABLE = "${{ vars.RESEARCH_DISPATCH_ENABLED }}"


def step(workflow: str, job: str, step_id: str) -> dict:
    jobs = yaml.safe_load((WORKFLOWS / workflow).read_text(encoding="utf-8"))["jobs"]
    return next(s for s in jobs[job]["steps"] if s.get("id") == step_id)


def run_guard(script: str, value: str, tmp_path: Path) -> tuple[str, str]:
    """Run the real script up to the end of its guard; report if it got past."""
    bash = shutil.which("bash")
    if not bash or "system32" in bash.lower():
        pytest.skip("no usable bash")
    head, tail = script.split("exit 0\n", 1)
    guard = head + "exit 0\nfi\necho PAST_THE_GUARD\n"
    assert tail.lstrip().startswith("fi\n")
    for name in ("output", "summary"):
        (tmp_path / name).write_text("", encoding="utf-8")
    done = subprocess.run([bash, "-c", guard], cwd=tmp_path, capture_output=True, text=True, check=True,
                          env={"DISPATCH_ENABLED": value, "TICKER_INPUT": "CRM",
                               "GITHUB_OUTPUT": "output", "GITHUB_STEP_SUMMARY": "summary"})
    return done.stdout, (tmp_path / "output").read_text(encoding="utf-8")


@pytest.mark.parametrize("value", ["false", "False", "FALSE"])
def test_false_skips_with_its_own_reason(value, tmp_path):
    select = step("research-agent-dispatch.yml", "select", "select")
    assert select["env"]["DISPATCH_ENABLED"] == VARIABLE
    stdout, output = run_guard(select["run"], value, tmp_path)
    assert "PAST_THE_GUARD" not in stdout
    assert {"ticker=", "skip=true", "skip_reason=research_dispatch_disabled"} <= set(output.splitlines())
    assert "switched off" in (tmp_path / "summary").read_text(encoding="utf-8")


@pytest.mark.parametrize("value", ["", "true", "0", "no"])
def test_anything_else_keeps_dispatch_on(value, tmp_path):
    for workflow, job, step_id in (("research-agent-dispatch.yml", "select", "select"),
                                   ("contract-backfill-continue.yml", "refill", "gate")):
        stdout, output = run_guard(step(workflow, job, step_id)["run"], value, tmp_path)
        assert "PAST_THE_GUARD" in stdout and output == ""


def test_the_guard_comes_before_any_pick_or_backlog_check():
    script = step("research-agent-dispatch.yml", "select", "select")["run"]
    guard = script.index("research_dispatch_disabled")
    assert guard < script.index("marvin_pick_ticker.py") < script.index("cursor_pr_slot.py backlog")


def test_the_refill_stops_too(tmp_path):
    gate = step("contract-backfill-continue.yml", "refill", "gate")
    assert gate["env"]["DISPATCH_ENABLED"] == VARIABLE
    _, output = run_guard(gate["run"], "false", tmp_path)
    assert output == "refill=false\n"


def test_both_research_callers_go_through_the_dispatcher():
    for workflow in ("marvin-deep-dive.yml", "daily-sync.yml"):
        jobs = yaml.safe_load((WORKFLOWS / workflow).read_text(encoding="utf-8"))["jobs"]
        assert any(j.get("uses") == "./.github/workflows/research-agent-dispatch.yml" for j in jobs.values()), workflow
