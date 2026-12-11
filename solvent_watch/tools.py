"""The agent's tools.

Two kinds, and the split is the design:

*read* tools — ``read_profile``, ``read_statement``, ``read_last_report``,
``list_recurring``, ``simulate_60d``, ``propose_fix``, ``compare_with_last_report``.
They answer questions about the raw statement, the previous state and the person.

*write* tools — ``write_weekly_card`` (a local file, no approval needed),
``draft_message`` (a local draft), ``send_draft`` and ``cancel_subscription``
(the two actions that reach outside and therefore sit behind ``interrupt_on``).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from langchain_core.tools import tool

from . import gate as gate_module
from . import planner as planner_module
from .effects import LocalEffectAdapter
from .forecast import forecast
from .ledger import analyse
from .profile import Profile
from .statement import parse_file
from .store import Store, new_id
from .util import krw, to_day, dumps


@dataclass
class Workspace:
    """State a single event run works against."""

    root: Path
    store: Store
    profile: Profile
    event: dict = field(default_factory=dict)
    at: str = ""
    run_id: str = ""
    current_report: dict | None = None
    base_dir: Path | None = None
    _ledger: Any = None
    _statement: Any = None

    @property
    def statement_path(self) -> str:
        return self.event.get("statement_path", "")

    def ledger(self):
        if self._ledger is None:
            self._statement = parse_file(self.statement_path)
            self._ledger = analyse(self._statement, today=self.event.get("as_of"))
        return self._ledger

    def statement(self):
        if self._statement is None:
            self._statement = parse_file(self.statement_path)
        return self._statement


def _price_hikes(ledger) -> list[dict]:
    hikes = []
    for series in ledger.recurring:
        if not series["flags"].get("price_hike"):
            continue
        hikes.append(
            {
                "key": series["key"],
                "name": series["name"],
                "prev_amount": series.get("previous_amount", series["amount"]),
                "amount": series["latest_amount"],
                "delta": series["flags"]["price_hike_amount"],
                "pct": round(
                    series["flags"]["price_hike_amount"]
                    / maxima(series.get("previous_amount", series["amount"])),
                    3,
                ),
            }
        )
    return hikes


def maxima(value: float) -> float:
    return value if value else 1.0


def _relative(path_text: str, base_dir) -> str:
    try:
        return str(Path(path_text).resolve().relative_to(Path(base_dir).resolve()))
    except (ValueError, AttributeError, TypeError):
        return str(path_text)


def build_report(ws: Workspace) -> dict:
    """Everything one statement means, in one record the gate can diff."""
    ledger = ws.ledger()
    statement = ws.statement()
    profile_dict = ws.profile.data
    result = forecast(ledger, profile_dict)
    result["seed"] = result.get("seed", 20261212)
    report = {
        "report_id": new_id("rep", statement.rows[-1].date, statement.fingerprint[:6]),
        "generated_at": ws.at,
        "as_of": ledger.today,
        "profile_source": _relative(ws.profile.source, ws.base_dir or ws.root),
        "statement": {
            "path": _relative(statement.path, ws.base_dir or ws.root),
            "fingerprint": statement.fingerprint,
            "period": {"start": statement.period[0], "end": statement.period[1]},
            "rows": len(statement.rows),
            "skipped": len(statement.skipped),
            "closing_balance": statement.closing_balance,
        },
        "forecast": result,
        "recurring": [
            {
                "id": s["id"],
                "key": s["key"],
                "name": s["name"],
                "category": s["category"],
                "sign": s["sign"],
                "cadence": s["cadence"],
                "amount": s["amount"],
                "latest_amount": s["latest_amount"],
                "day_of_month": s["day_of_month"],
                "next_due_date": s["next_due_date"],
                "confidence": round(s["confidence"], 2),
                "flags": s["flags"],
            }
            for s in ledger.recurring
        ],
        "suspected_new": ledger.suspected_new,
        "price_hikes": _price_hikes(ledger),
        "income_streams": ledger.income.get("streams", []),
    }
    return report


def make_tools(ws: Workspace) -> list:
    adapter = LocalEffectAdapter(ws.store, at=ws.at)

    @tool
    def read_profile() -> str:
        """이 사용자의 프로필(저축 목표, 선호, 침묵 기준)을 읽는다. 판단 전에 항상 먼저 확인한다."""
        payload = ws.profile.as_dict()
        payload["source"] = _relative(payload.get("source", ""), ws.base_dir or ws.root)
        return dumps(payload)

    @tool
    def read_statement(path: str) -> str:
        """새로 도착한 명세서 원문을 읽는다. 파일 경로는 이벤트에 주어진 그대로 넣는다."""
        statement = ws.statement()
        head = [
            f"{tx.date} | {tx.desc} | {'+' if tx.amount > 0 else ''}{tx.amount:,} | {tx.category}"
            for tx in statement.rows[:8]
        ]
        tail = [
            f"{tx.date} | {tx.desc} | {'+' if tx.amount > 0 else ''}{tx.amount:,} | {tx.category}"
            for tx in statement.rows[-5:]
        ]
        def rel(path_text: str) -> str:
            try:
                return str(Path(path_text).resolve().relative_to(ws.base_dir.resolve()))
            except (ValueError, AttributeError):
                return path_text

        return dumps(
            {
                "path": rel(statement.path),
                "fingerprint": statement.fingerprint,
                "period": {"start": statement.period[0], "end": statement.period[1]},
                "rows": len(statement.rows),
                "skipped_rows": statement.skipped[:5],
                "opening_balance": statement.opening_balance,
                "closing_balance": statement.closing_balance,
                "first_rows": head,
                "last_rows": tail,
            }
        )

    @tool
    def read_last_report() -> str:
        """사용자가 마지막으로 실제 본 보고서(기준선)를 읽는다. 없으면 null."""
        last = ws.store.last_notified()
        if not last:
            return dumps({"last_notified_report": None, "note": "아직 사용자에게 보고한 적이 없습니다."})
        return dumps(
            {
                "last_notified_report": {
                    "report_id": last["report_id"],
                    "as_of": last["as_of"],
                    "forecast": {
                        "p10_zero_date": last["forecast"].get("p10_zero_date"),
                        "p50_end": last["forecast"].get("p50_end"),
                        "prob_touch_zero": last["forecast"].get("prob_touch_zero"),
                    },
                    "recurring": [
                        {"name": r["name"], "amount": r["amount"], "next_due_date": r["next_due_date"]}
                        for r in last.get("recurring", [])
                        if r.get("sign") == "out"
                    ],
                    "suspected_new": last.get("suspected_new", []),
                    "price_hikes": last.get("price_hikes", []),
                }
            }
        )

    @tool
    def list_recurring(path: str) -> str:
        """명세서에서 반복 결제·소득을 근거(간격, 금액)와 함께 뽑는다."""
        ledger = ws.ledger()
        return dumps(
            {
                "recurring": [
                    {
                        "name": s["name"],
                        "sign": s["sign"],
                        "amount": s["amount"],
                        "latest_amount": s["latest_amount"],
                        "cadence": s["cadence"],
                        "next_due_date": s["next_due_date"],
                        "occurrences": s["occurrences"],
                        "confidence": round(s["confidence"], 2),
                        "evidence": s["evidence"],
                        "flags": s["flags"],
                    }
                    for s in ledger.recurring
                ],
                "suspected_new": ledger.suspected_new,
            }
        )

    @tool
    def simulate_60d(path: str) -> str:
        """60일 현금흐름을 1,200경로로 시뮬레이션해 p10·중간값·0원 도달일·이번 주 상한을 낸다."""
        ledger = ws.ledger()
        result = forecast(ledger, ws.profile.data)
        ws.event["_baseline_forecast"] = {
            k: result[k]
            for k in (
                "start",
                "horizon_days",
                "paths",
                "p10_zero_date",
                "prob_touch_zero",
                "p50_end",
                "p10_end",
                "safe_to_spend_7d",
                "min_p10_7d",
            )
        }
        return dumps(
            {
                "start": result["start"],
                "horizon_days": result["horizon_days"],
                "paths": result["paths"],
                "start_balance": ledger.start_balance,
                "p10_zero_date": result["p10_zero_date"],
                "prob_touch_zero": result["prob_touch_zero"],
                "p10_trough": result["p10_trough"],
                "p50_end": result["p50_end"],
                "monthly_saving_p50": result.get("monthly_saving_p50"),
                "p10_end": result["p10_end"],
                "safe_to_spend_7d": result["safe_to_spend_7d"],
                "monthly_savings_target": ws.profile.savings_target,
                "next_income": [
                    {"name": s["name"], "amount": s["amount"], "due": s["next_due_date"]}
                    for s in ledger.income.get("streams", [])
                ],
                "curve_note": "p10은 1,200경로 중 하위 10% 경로의 잔고입니다.",
            }
        )

    @tool
    def compare_with_last_report(path: str) -> str:
        """새 명세서를 마지막으로 보고한 보고서와 비교해 말할지(alert) 침묵할지 판정한다."""
        report = build_report(ws)
        ws.current_report = report
        ws.store.save_report(report)
        processed = set(ws.store.processed())
        verdict = gate_module.evaluate(
            ws.store.last_notified(),
            report,
            ws.profile,
            processed_fingerprints=processed,
            rejected_signatures=ws.store.rejected_signatures(),
        )
        return dumps({"report_id": report["report_id"], **verdict})

    @tool
    def propose_fix(path: str) -> str:
        """현금흐름 위험을 고칠 가장 싼 방법을 찾아 이 사용자의 선호 순서로 정렬한다."""
        if ws.current_report is None:
            raise RuntimeError("compare_with_last_report 를 먼저 호출해야 합니다")
        base = dict(ws.current_report["forecast"])
        base.setdefault("seed", 20261212)
        base.setdefault("paths", 1200)
        base.setdefault("horizon_days", 60)
        base.setdefault("start", ws.ledger().today)
        result = planner_module.propose(
            ws.ledger(),
            ws.profile,
            base,
            rejected=ws.store.rejected_signatures(),
            cancel_blocked=ws.store.cancel_refused_recently(ws.at),
        )
        ws.event["_proposals"] = result
        compact = {
            "policy": result["policy"],
            "baseline": result["baseline"],
            "chosen": [
                {
                    key: value
                    for key, value in c.items()
                    if key
                    in (
                        "kind",
                        "target_id",
                        "target_key",
                        "target_name",
                        "description",
                        "cost_note",
                        "signature",
                        "from_date",
                        "to_date",
                        "shift_days",
                        "effect",
                    )
                }
                for c in result["chosen"]
            ],
            "suppressed": [
                {"kind": c["kind"], "target_name": c["target_name"], "signature": c["signature"]}
                for c in result["suppressed"]
            ],
            "others_considered": [
                {"kind": c["kind"], "target_name": c["target_name"], "days_gained": c["effect"]["days_gained"]}
                for c in result["candidates"]
                if c not in result["chosen"]
            ],
        }
        return dumps(compact)

    @tool
    def write_weekly_card() -> str:
        """이번 주 지출 상한 카드를 로컬 파일로 남긴다(외부 영향 없음, 승인 불필요)."""
        if ws.current_report is None:
            raise RuntimeError("compare_with_last_report 를 먼저 호출해야 합니다")
        markdown = card_markdown(ws.current_report, ws.profile)
        card_id = new_id("card", ws.at)
        path = ws.root / "state" / "cards" / f"{card_id}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(markdown, encoding="utf-8")
        shown = _relative(path, ws.base_dir or ws.root)
        ws.event.setdefault("_artifacts", []).append({"kind": "weekly_card", "path": shown})
        return dumps({"card_id": card_id, "path": shown, "lines": len(markdown.splitlines())})

    @tool
    def draft_message(kind: str, target_key: str, to: str, subject: str, body: str) -> str:
        """외부로 나갈 메시지 초안을 만든다. 아직 아무것도 보내지 않는다."""
        draft = {
            "draft_id": new_id("draft", ws.at, target_key),
            "kind": kind,
            "target_key": target_key,
            "signature": f"{kind}:{target_key}" if kind != "bill_date_shift" else f"bill_date_shift:{target_key}",
            "channel": "문의 메시지",
            "to": to,
            "subject": subject,
            "body": body,
            "status": "draft",
            "created_at": ws.at,
            "run_id": ws.run_id,
        }
        ws.store.create_draft(draft)
        return dumps({"draft_id": draft["draft_id"], "status": "draft", "preview": body.splitlines()[:2]})

    @tool
    def send_draft(draft_id: str) -> str:
        """(승인 필요) 준비된 초안을 실제로 발송한다. 사용자 승인 없이는 실행되지 않는다."""
        draft = ws.store.get_draft(draft_id)
        if not draft:
            raise ValueError(f"초안을 찾을 수 없습니다: {draft_id}")
        receipt = adapter.send_message(draft)
        return dumps({"sent": True, "receipt_id": receipt["receipt_id"], "to": draft["to"], "subject": draft["subject"]})

    @tool
    def cancel_subscription(target_key: str, merchant: str, reason: str) -> str:
        """(승인 필요) 구독을 실제로 해지 요청한다. 사용자 승인 없이는 실행되지 않는다."""
        receipt = adapter.cancel_subscription(merchant=merchant, target_key=target_key, reason=reason)
        return dumps({"cancelled": True, "receipt_id": receipt["receipt_id"], "merchant": merchant})

    return [
        read_profile,
        read_statement,
        read_last_report,
        list_recurring,
        simulate_60d,
        compare_with_last_report,
        propose_fix,
        write_weekly_card,
        draft_message,
        send_draft,
        cancel_subscription,
    ]


GATED_TOOLS = {"send_draft": True, "cancel_subscription": True}


def card_markdown(report: dict, profile: Profile) -> str:
    """The one artifact a person can act on this week, with its own evidence."""
    fc = report["forecast"]
    start = fc["start"]
    zero = fc.get("p10_zero_date")
    lines = [
        f"# 이번 주 쓸 수 있는 돈 — {start} 기준",
        "",
        f"- **이번 주 지출 상한: {krw(fc['safe_to_spend_7d'])}**",
        f"- 60일 뒤 중간값 잔고: {krw(fc['p50_end'])} (목표 {krw(profile.savings_target)})",
    ]
    if zero:
        lines.append(
            f"- 1,200경로 중 하위 10%는 **{zero}**에 잔고가 0원이 됩니다 "
            f"(0원에 닿을 확률 {fc['prob_touch_zero'] * 100:.0f}%)"
        )
    else:
        lines.append("- 60일 안에 잔고가 0원에 닿는 경로는 하위 10%에도 없습니다")
    bills = [r for r in report["recurring"] if r["sign"] == "out"][:4]
    if bills:
        lines.append("")
        lines.append("근거 — 다음 고정 지출")
        for bill in bills:
            lines.append(f"- {bill['name']}: {krw(bill['amount'])}, 다음 {bill['next_due_date']}")
    incomes = report.get("income_streams", [])
    if incomes:
        lines.append("")
        lines.append("근거 — 다음 입금")
        for stream in incomes:
            lines.append(f"- {stream['name']}: {krw(stream['amount'])}, 예정 {stream['next_due_date']}")
    lines.append("")
    lines.append("_계산: 명세서 원문 + 1,200경로 시뮬레이션. 변화가 없으면 다음에는 알리지 않습니다._")
    return "\n".join(lines) + "\n"
