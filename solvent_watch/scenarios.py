"""The demo scenario: eight events, one person, one autumn to spring.

Each step is an event file a real inbox or a real deposit app would hand the
agent. Nothing is scripted inside the agent — the same binary handles every step,
and what it decides comes from the gate and the planner.

    01 baseline      2026-11-30  first statement: one baseline card, then quiet
    02 alert         2026-12-31  new subscription + price rise + a danger date 31
                                  days closer: alert, card, 납부일 변경 draft
    03 approve       (human)     the user approves the draft: it is sent, receipt
    04 resolved      2027-01-31  the approved change and a better month: one line
    05 silence       2027-01-31  the bank re-issues the same month with a fuller
                                  description: same numbers, zero lines
    06 duplicate     (re-send)   the same file arrives again: no work, no message
    07 reject        2027-02-28  vacation pay cuts income; the agent asks once
                                  about cancelling the gym membership; refused
    08 no-reproposal 2027-03-31  a new subscription appears; the refusal is
                                  respected and the cancellation is not asked again
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from .profile import load_profile
from .runner import RunOutcome, Runner
from .store import Store

BASE_EVENTS = [
    {
        "run_id": "01-baseline",
        "event_id": "ev-01",
        "kind": "statement",
        "received_at": "2026-12-01T08:10:00+09:00",
        "as_of": "2026-11-30",
        "statement_path": "events/statement_2026-11-30.csv",
        "note": "11월 명세서가 통장 앱에서 내려받아졌다",
    },
    {
        "run_id": "02-alert",
        "event_id": "ev-02",
        "kind": "statement",
        "received_at": "2027-01-01T09:05:00+09:00",
        "as_of": "2026-12-31",
        "statement_path": "events/statement_2026-12-31.csv",
        "note": "12월 명세서. 유튜브 프리미엄 신규, 넷플릭스 인상",
    },
    # 03 is filled in at run time: it needs the draft id from 02.
    {
        "run_id": "04-resolved",
        "event_id": "ev-04",
        "kind": "statement",
        "received_at": "2027-02-01T08:40:00+09:00",
        "as_of": "2027-01-31",
        "statement_path": "events/statement_2027-01-31.csv",
        "note": "1월 명세서. 납부일 변경이 반영됐고 지출이 줄었다",
    },
    {
        "run_id": "05-silence",
        "event_id": "ev-05",
        "kind": "statement",
        "received_at": "2027-02-01T19:22:00+09:00",
        "as_of": "2027-01-31",
        "statement_path": "events/statement_2027-01-31_reissue.csv",
        "note": "은행이 같은 1월분을 적요만 고쳐 다시 내려줬다 (숫자는 같다)",
    },
    {
        "run_id": "06-duplicate",
        "event_id": "ev-06",
        "kind": "statement",
        "received_at": "2027-02-01T19:48:00+09:00",
        "as_of": "2027-01-31",
        "statement_path": "events/statement_2027-01-31_reissue_resend.csv",
        "note": "방금 받은 파일이 한 번 더 도착했다 (내용 동일)",
    },
    {
        "run_id": "07-reject",
        "event_id": "ev-07",
        "kind": "statement",
        "received_at": "2027-03-01T08:15:00+09:00",
        "as_of": "2027-02-28",
        "statement_path": "events/statement_2027-02-28.csv",
        "note": "2월 명세서. 방학이라 급여가 줄고 쿠팡와우가 인상됐다",
        "decisions": [
            {
                "tool": "cancel_subscription",
                "decision": "reject",
                "message": "헬스장은 계속 다닐 거야. 그건 빼줘.",
            }
        ],
    },
    {
        "run_id": "08-no-reproposal",
        "event_id": "ev-08",
        "kind": "statement",
        "received_at": "2027-04-01T08:30:00+09:00",
        "as_of": "2027-03-31",
        "statement_path": "events/statement_2027-03-31.csv",
        "note": "3월 명세서. 스포티파이 프리미엄이 새로 잡혔다",
    },
]


def approval_event(draft_id: str, run_id: str = "03-approve") -> dict:
    return {
        "run_id": run_id,
        "event_id": "ev-03",
        "kind": "approval",
        "received_at": "2027-01-01T21:32:00+09:00",
        "as_of": "2027-01-01",
        "draft_id": draft_id,
        "decision_note": "보내줘",
        "decisions": [{"tool": "send_draft", "decision": "approve", "message": ""}],
    }


def run_demo(base_dir: str | Path, *, model: str | None = None, fresh: bool = True) -> list[RunOutcome]:
    base = Path(base_dir)
    if fresh:
        for name in ("state", "runs"):
            target = base / name
            if target.exists():
                shutil.rmtree(target)
    runner = Runner(base, model=model)
    outcomes: list[RunOutcome] = []
    for event in BASE_EVENTS:
        outcome = runner.run_event(dict(event))
        outcomes.append(outcome)
        if event["run_id"] == "02-alert":
            drafts = [d for d in runner.store.drafts() if d.get("status") == "draft"]
            if drafts:
                outcomes.append(runner.run_event(approval_event(drafts[-1]["draft_id"])))
            else:  # nothing was drafted: skip the approval step rather than fake one
                outcomes.append(
                    RunOutcome(
                        run_id="03-approve-skipped",
                        event={},
                        decision="noop",
                        notify="",
                        verdict=None,
                        trace={},
                        directory=base / "runs" / "03-approve-skipped",
                    )
                )

    # Keep the end state next to the traces: the decisions, receipts and drafts are
    # part of the evidence, and the repo does not ship a live state/.
    final_state = base / "runs" / "final-state"
    if (base / "state").exists():
        if final_state.exists():
            shutil.rmtree(final_state)
        shutil.copytree(base / "state", final_state)
    (base / "runs" / "index.json").write_text(
        json.dumps(
            [
                {
                    "run_id": outcome.run_id,
                    "decision": outcome.decision,
                    "notify_lines": outcome.notify_lines,
                    "event": outcome.event.get("event_id"),
                    "kind": outcome.event.get("kind"),
                    "statement": str(Path(str(outcome.event.get("statement_path", ""))).relative_to(base))
                    if outcome.event.get("statement_path")
                    else None,
                }
                for outcome in outcomes
            ],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return outcomes


def summarise(outcomes: list[RunOutcome]) -> str:
    lines = []
    for outcome in outcomes:
        lines.append(
            f"{outcome.run_id:20s} {outcome.decision:10s} {outcome.notify_lines}줄  "
            f"{Path(str(outcome.event.get('statement_path', '-'))).name}"
        )
    return "\n".join(lines)
