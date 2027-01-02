"""A research pull request whose JSON does not parse must fail."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lint_pr_research as lint  # noqa: E402
import validate_research_pr_provenance as provenance  # noqa: E402

PASTED = '{\n  "evidence_hash": "abc",  // pragma: allowlist secret\n  "status": "awaiting_review"\n}\n'


def test_a_pasted_comment_is_reported_by_file(tmp_path):
    draft = "CRM/research/falsifier_drafts/a.json"
    good = "CRM/research/agent_run_state.json"
    for relative, text in ((draft, PASTED), (good, json.dumps({"a": "https://example.com"}))):
        (tmp_path / relative).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / relative).write_text(text, encoding="utf-8")
    errors = lint.json_errors([draft, good, "CRM/research/deleted.json", "CRM/research/note.md"], tmp_path)
    assert len(errors) == 1 and errors[0].startswith(draft)


def test_the_pull_request_lint_fails_on_it(monkeypatch, tmp_path, capsys):
    path = tmp_path / "CRM/research/agent_run_state.json"
    path.parent.mkdir(parents=True)
    names = tmp_path / "files.txt"
    names.write_text("CRM/research/agent_run_state.json\n", encoding="utf-8")
    monkeypatch.setattr(lint, "json_errors", lambda paths, check=lint.json_errors: check(paths, tmp_path))
    monkeypatch.setattr(lint, "_lint_tickers", lambda *args: 0)
    monkeypatch.setattr(sys, "argv", ["lint_pr_research.py", "--name-only-file", str(names)])
    path.write_text(PASTED, encoding="utf-8")
    assert lint.main() == 1
    assert "FAIL invalid JSON" in capsys.readouterr().out
    path.write_text("{}", encoding="utf-8")
    assert lint.main() == 0


def test_the_merge_gate_no_longer_tolerates_comments(tmp_path):
    path = tmp_path / "agent_run_state.json"
    path.write_text(PASTED, encoding="utf-8")
    with pytest.raises(ValueError):
        provenance.read_json(path)
