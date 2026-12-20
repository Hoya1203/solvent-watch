"""Run the 판정 검증 세트 (`eval/cases.json`) against the real gate and planner.

    python eval/run_eval.py

The cases are hand-written and separate from the eight shipped demo events.
Gate cases call the same ``solvent_watch.gate.evaluate`` the agent uses, planner
cases call ``solvent_watch.planner.propose`` on the shipped statements, and demo
cases read the actual ``runs/index.json`` produced by ``python -m solvent_watch
demo``. Every number in ``eval/results.json`` comes from running this code.
"""

from __future__ import annotations

import copy
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from solvent_watch.forecast import forecast  # noqa: E402
from solvent_watch.gate import evaluate  # noqa: E402
from solvent_watch.ledger import analyse  # noqa: E402
from solvent_watch.planner import propose  # noqa: E402
from solvent_watch.profile import DEFAULTS, Profile, _merge, load_profile  # noqa: E402
from solvent_watch.statement import parse_file  # noqa: E402


def _deep_merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (extra or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def _profile(overrides: dict | None = None, base: dict | None = None) -> Profile:
    data = _merge(DEFAULTS, _deep_merge(base or json.loads((ROOT / "profile.json").read_text(encoding="utf-8")), overrides or {}))
    return Profile(data=data, source="<eval>")


def _run_gate(case: dict, defaults: dict) -> dict:
    prev = None if case.get("prev", "default") is None else _deep_merge(defaults["prev"], case.get("prev") or {})
    new = _deep_merge(defaults["new"], case.get("new") or {})
    if case.get("prev", "default") == "default":
        prev = _deep_merge(defaults["prev"], {})
    profile = _profile(case.get("profile"))
    verdict = evaluate(
        prev,
        new,
        profile,
        processed_fingerprints=set(case.get("processed") or []),
        rejected_signatures=set(case.get("rejected") or []),
    )
    return verdict


def _run_planner(case: dict) -> dict:
    name = {"dec": "statement_2026-12-31.csv", "feb": "statement_2027-02-28.csv"}[case["statement"]]
    as_of = {"dec": "2026-12-31", "feb": "2027-02-28"}[case["statement"]]
    statement = parse_file(ROOT / "events" / name)
    ledger = analyse(statement, today=as_of)
    profile = _profile(case.get("profile"))
    fc = forecast(ledger, profile.data)
    rejected: set[str] = set()
    if case.get("reject_first"):
        first = propose(ledger, profile, fc)
        rejected = {c["signature"] for c in first["candidates"] if c["kind"] == "cancel"}
    result = propose(ledger, profile, fc, rejected=rejected) if rejected else propose(ledger, profile, fc)
    return {"chosen": result["chosen"], "candidates": result["candidates"], "suppressed": result.get("suppressed", [])}


def main() -> int:
    spec = json.loads((ROOT / "eval" / "cases.json").read_text(encoding="utf-8"))
    defaults = spec["gate_defaults"]
    demo_index = {
        item["run_id"]: item
        for item in json.loads((ROOT / "runs" / "index.json").read_text(encoding="utf-8"))
    }

    results = []
    for case in spec["cases"]:
        expected = case["expect"]
        kind = case["kind"]
        if kind == "gate":
            verdict = _run_gate(case, defaults)
            codes = [r["code"] for r in verdict["reasons"]]
            if expected["decision"] in {"baseline", "duplicate"}:
                codes = [r["code"] for r in verdict["ignored"]] or codes
            elif expected["decision"] == "resolved":
                codes = [r["code"] for r in verdict["resolved"]] or codes
            suppressed = [r["signature"] for r in verdict["suppressed"]]
            ok = verdict["decision"] == expected["decision"] and codes == expected["codes"]
            if "suppressed" in expected:
                ok = ok and suppressed == expected["suppressed"]
            actual = {"decision": verdict["decision"], "codes": codes, "suppressed": suppressed, "lines": len(verdict["lines"])}
        elif kind == "planner":
            result = _run_planner(case)
            chosen = [c["kind"] for c in result["chosen"]]
            kinds = [c["kind"] for c in result["candidates"]]
            ok = True
            if "first_kind" in expected:
                ok = ok and bool(chosen) and chosen[0] == expected["first_kind"]
            if "absent_kind" in expected:
                scope = kinds if expected.get("absent_scope") == "candidates" else chosen
                ok = ok and expected["absent_kind"] not in scope
            if expected.get("suppressed"):
                ok = ok and bool(result["suppressed"])
            actual = {"chosen": chosen, "candidates": kinds, "suppressed": bool(result["suppressed"])}
        else:
            item = demo_index.get(case["run_id"])
            ok = bool(item) and item["decision"] == expected["decision"] and item["notify_lines"] == expected["notify_lines"]
            actual = item or {"missing": True}
        results.append(
            {
                "id": case["id"],
                "group": case["group"],
                "title": case["title"],
                "expected": expected,
                "actual": actual,
                "ok": ok,
            }
        )

    total = len(results)
    passed = sum(1 for r in results if r["ok"])
    groups: dict[str, dict[str, int]] = {}
    for row in results:
        bucket = groups.setdefault(row["group"], {"total": 0, "passed": 0})
        bucket["total"] += 1
        bucket["passed"] += int(row["ok"])
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "total": total,
        "passed": passed,
        "groups": groups,
        "cases": results,
    }
    out = ROOT / "eval" / "results.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"eval: {passed}/{total} 일치")
    for name, bucket in groups.items():
        print(f"  {name}: {bucket['passed']}/{bucket['total']}")
    for row in results:
        if not row["ok"]:
            print(f"  FAIL {row['id']} {row['title']} expected={row['expected']} actual={row['actual']}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
