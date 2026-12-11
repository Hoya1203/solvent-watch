"""End to end: the real Deep Agents graph, the real interrupt gate, one story.

The `demo` fixture runs the eight shipped events once per test session; assertions
below read what it actually produced — receipts, decisions, traces and messages.
"""

from __future__ import annotations

import json

from deepagents import create_deep_agent  # noqa: F401  (import proves the harness is real)
from langgraph.checkpoint.memory import InMemorySaver

from solvent_watch.agent import build_agent
from solvent_watch.tools import GATED_TOOLS


def test_the_eight_events_produce_the_intended_decisions(demo):
    decisions = {run_id: outcome.decision for run_id, outcome in demo["outcomes"].items()}
    assert decisions == {
        "01-baseline": "baseline",
        "02-alert": "alert",
        "03-approve": "approved",
        "04-resolved": "resolved",
        "05-silence": "silence",
        "06-duplicate": "duplicate",
        "07-reject": "alert",
        "08-no-reproposal": "alert",
    }


def test_silence_is_zero_lines_on_disk(demo):
    for run_id in ("01-baseline", "05-silence", "06-duplicate"):
        path = demo["base"] / "runs" / run_id / "notify.md"
        assert path.read_text(encoding="utf-8") == "", f"{run_id}가 아무 말도 하지 않아야 합니다"
    assert demo["outcomes"]["05-silence"].notify_lines == 0


def test_the_alert_run_never_sends_before_approval(demo):
    alert = demo["outcomes"]["02-alert"]
    assert alert.pending, "발송은 승인 대기로 끝나야 합니다"
    assert alert.pending[0]["tool"] == "send_draft"
    drafts = json.loads((demo["base"] / "runs" / "final-state" / "outbox").glob("draft-*.json").__next__().read_text(encoding="utf-8"))
    assert drafts["status"] == "sent"  # sent later, by the approval run


def test_nothing_left_the_building_before_the_user_said_yes(demo):
    receipts = list((demo["base"] / "runs" / "final-state" / "receipts").glob("*.json"))
    assert len(receipts) == 1, "한 번의 승인 = 한 번의 실행"
    receipt = json.loads(receipts[0].read_text(encoding="utf-8"))
    assert "납부일" in receipt["subject"]
    assert "LocalEffectAdapter" in receipt["note"]


def test_the_approval_run_executes_and_records_it(demo):
    approve = demo["outcomes"]["03-approve"]
    assert approve.decision == "approved"
    assert "보냈습니다" in approve.notify
    assert approve.decisions[0]["tool"] == "send_draft"
    assert approve.decisions[0]["decision"] == "approve"


def test_the_refusal_is_recorded_and_never_repeated(demo):
    store_state = demo["base"] / "runs" / "final-state" / "decisions.jsonl"
    entries = [json.loads(line) for line in store_state.read_text(encoding="utf-8").splitlines() if line.strip()]
    rejected = [entry for entry in entries if entry["status"] == "rejected"]
    assert rejected and rejected[0]["signature"].startswith("cancel:")
    assert "헬스장" in rejected[0]["message"]

    later = demo["outcomes"]["08-no-reproposal"]
    assert "다시 올리지 않았습니다" in later.notify
    assert "정기결제를 해지합니다" not in later.notify
    assert demo["outcomes"]["07-reject"].decisions[0]["decision"] == "reject"


def test_every_run_left_a_trace_in_langsmith_shape(demo):
    for run_id, outcome in demo["outcomes"].items():
        trace = json.loads((outcome.directory / "trace.json").read_text(encoding="utf-8"))
        assert trace["run_type"] == "chain"
        assert trace["outputs"]["decision"] == outcome.decision
        event = trace["inputs"]["event"]
        assert event.get("statement_path") or event.get("kind") == "approval"
        assert isinstance(trace["child_runs"], list)
        names = [child["name"] for child in trace["child_runs"]]
        if run_id not in {"03-approve"}:
            assert "compare_with_last_report" in names
        for child in trace["child_runs"]:
            assert child["run_type"] in {"llm", "tool"}
            assert "start_time" in child and "end_time" in child


def test_the_alert_trace_shows_the_read_tool_on_the_raw_file(demo):
    trace = json.loads((demo["outcomes"]["02-alert"].directory / "trace.json").read_text(encoding="utf-8"))
    statement_call = next(c for c in trace["child_runs"] if c["name"] == "read_statement")
    assert statement_call["inputs"]["args"]["path"].endswith("statement_2026-12-31.csv")
    assert "fingerprint" in statement_call["outputs"]["result"]
    assert "rows" in statement_call["outputs"]["result"]


def test_the_gate_protects_exactly_the_outbound_tools():
    assert GATED_TOOLS == {"send_draft": True, "cancel_subscription": True}


def test_the_graph_really_uses_deep_agents_middleware(repo_root, workspace):
    from solvent_watch.profile import load_profile
    from solvent_watch.runner import Runner
    from solvent_watch.store import Store
    from solvent_watch.tools import Workspace

    base = workspace["base"]
    ws = Workspace(
        root=base,
        base_dir=base,
        store=Store(base),
        profile=load_profile(base / "profile.json"),
        event={"statement_path": str(base / "events" / "statement_2026-11-30.csv"), "as_of": "2026-11-30"},
    )
    graph = build_agent(ws)
    nodes = list(graph.get_graph().nodes)
    assert any("HumanInTheLoopMiddleware" in node for node in nodes)
    assert isinstance(Runner(base).store, Store)
    assert InMemorySaver is not None
