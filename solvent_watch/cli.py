"""Command line entry point.

    python -m solvent_watch demo                 # the whole eight-event story
    python -m solvent_watch run events/ev.json   # one event
    python -m solvent_watch report               # what the runs decided
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .profile import load_agents_md, load_profile
from .runner import Runner
from .scenarios import run_demo, summarise


def _root() -> Path:
    return Path(__file__).resolve().parent.parent


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="solvent_watch", description="Solvent Watch — a cash-flow watcher that speaks only when something changed")
    sub = parser.add_subparsers(dest="command", required=True)

    demo = sub.add_parser("demo", help="replay the eight-event demo from a clean state")
    demo.add_argument("--model", default=None, help="e.g. anthropic:claude-sonnet-4-5 (default: local policy model)")
    demo.add_argument("--keep-state", action="store_true", help="do not reset state/ and runs/")

    run = sub.add_parser("run", help="process one event file")
    run.add_argument("event", help="path to an event json")
    run.add_argument("--model", default=None)

    report = sub.add_parser("report", help="summarise the traces in runs/")
    report.add_argument("--runs", default=None)

    args = parser.parse_args(argv)
    root = _root()

    if args.command == "demo":
        outcomes = run_demo(root, model=args.model, fresh=not args.keep_state)
        print(f"프로필: {load_profile(root / 'profile.json').changelog()}")
        print()
        print(summarise(outcomes))
        print()
        print(f"실행 기록: {root / 'runs'}")
        return 0

    if args.command == "run":
        runner = Runner(root, model=args.model)
        outcome = runner.run_event(args.event)
        print(f"[{outcome.run_id}] decision={outcome.decision} lines={outcome.notify_lines}")
        if outcome.notify:
            print("-" * 60)
            print(outcome.notify)
        if outcome.pending:
            print("-" * 60)
            print("승인 대기:", json.dumps(outcome.pending, ensure_ascii=False))
        print(f"기록: {outcome.directory}")
        return 0

    runs = Path(args.runs) if args.runs else root / "runs"
    index = runs / "index.json"
    if index.exists():
        for item in json.loads(index.read_text(encoding="utf-8")):
            print(f"{item['run_id']:20s} {item['decision']:12s} {item['notify_lines']}줄")
        return 0
    print(f"index.json 없음: {runs}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
