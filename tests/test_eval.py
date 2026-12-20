"""The separate validation set (eval/cases.json) must agree with the shipped rules."""

from __future__ import annotations

import json
import subprocess
import sys


def test_validation_set_matches_the_gate_and_planner(repo_root):
    run = subprocess.run(
        [sys.executable, str(repo_root / "eval" / "run_eval.py")],
        cwd=repo_root,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert run.returncode == 0, run.stdout + run.stderr
    summary = json.loads((repo_root / "eval" / "results.json").read_text(encoding="utf-8"))
    assert summary["total"] == len(summary["cases"])
    assert summary["passed"] == summary["total"], [row["id"] for row in summary["cases"] if not row["ok"]]
    assert set(summary["groups"]) == {"판정", "개인화", "예제 8장면"}
