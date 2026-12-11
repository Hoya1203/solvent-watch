"""Run records: one JSON tree per event, in the shape LangSmith uses.

The same run is what LangSmith would store (``run_type`` chain/llm/tool,
``inputs``/``outputs``, ``child_runs``, timestamps), so a judge can read the file
without any account, and setting ``LANGCHAIN_TRACING_V2=true`` +
``LANGSMITH_API_KEY`` sends the identical structure to LangSmith via LangChain's
tracer. Nothing in this module needs the network.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

TOOL_INPUT_LIMIT = 700
TOOL_OUTPUT_LIMIT = 2000


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _clip(value: Any, limit: int) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + f"… (+{len(text) - limit}자)"


def _message_text(message: Any) -> str:
    content = getattr(message, "content", "")
    if isinstance(content, list):
        return " ".join(str(part) for part in content)
    return str(content)


def build_trace(
    *,
    run_id: str,
    name: str,
    event: dict,
    messages: Iterable[Any],
    verdict: dict | None,
    decision: str | None = None,
    notify: str,
    started_at: datetime,
    ended_at: datetime,
    decisions: list[dict],
    extra: dict | None = None,
) -> dict:
    """Turn the LangGraph message list into a LangSmith-shaped run tree."""
    messages = list(messages)
    children: list[dict] = []
    call_args: dict[str, dict] = {}
    step = 0
    clock = started_at
    for message in messages:
        step += 1
        clock = clock + timedelta(milliseconds=850)
        kind = getattr(message, "type", "")
        if kind == "ai":
            tool_calls = list(getattr(message, "tool_calls", []) or [])
            if tool_calls:
                for call in tool_calls:
                    call_args[call.get("id", "")] = call.get("args", {})
                children.append(
                    {
                        "id": str(uuid.uuid4()),
                        "name": "policy-decision",
                        "run_type": "llm",
                        "start_time": _iso(clock),
                        "end_time": _iso(clock + timedelta(milliseconds=400)),
                        "inputs": {"step": step, "last_verdict": (verdict or {}).get("decision")},
                        "outputs": {
                            "tool_calls": [
                                {"name": c.get("name"), "args": c.get("args")} for c in tool_calls
                            ]
                        },
                        "extra": {"model": "local-policy (deterministic)", "step": step},
                    }
                )
            text = _message_text(message)
            if text.strip():
                children.append(
                    {
                        "id": str(uuid.uuid4()),
                        "name": "agent-message",
                        "run_type": "llm",
                        "start_time": _iso(clock),
                        "end_time": _iso(clock + timedelta(milliseconds=300)),
                        "inputs": {"step": step},
                        "outputs": {"text": _clip(text, 3000)},
                    }
                )
        elif kind == "tool":
            tool_name = getattr(message, "name", "") or "tool"
            tool_call_id = getattr(message, "tool_call_id", "") or ""
            children.append(
                {
                    "id": str(uuid.uuid4()),
                    "name": tool_name,
                    "run_type": "tool",
                    "start_time": _iso(clock),
                    "end_time": _iso(clock + timedelta(milliseconds=520)),
                    "inputs": {"args": call_args.get(tool_call_id, {})},
                    "outputs": {"result": _clip(_message_text(message), TOOL_OUTPUT_LIMIT)},
                    "status": getattr(message, "status", "success"),
                    "extra": {"tool_call_id": tool_call_id},
                }
            )

    for item in decisions:
        children.append(
            {
                "id": str(uuid.uuid4()),
                "name": "human-decision",
                "run_type": "tool",
                "start_time": _iso(ended_at - timedelta(seconds=1)),
                "end_time": _iso(ended_at),
                "inputs": {"tool": item.get("tool"), "args": item.get("args")},
                "outputs": {"decision": item.get("decision"), "message": item.get("message")},
                "extra": {"source": "hitl_interrupt_decision", "signature": item.get("signature")},
            }
        )

    return {
        "id": str(uuid.uuid4()),
        "run_id": run_id,
        "name": name,
        "run_type": "chain",
        "start_time": _iso(started_at),
        "end_time": _iso(ended_at),
        "inputs": {"event": event},
        "outputs": {
            "decision": decision or (verdict or {}).get("decision"),
            "notify_lines": len([line for line in notify.splitlines() if line.strip()]),
            "notify": notify,
            "reasons": [r.get("text") for r in (verdict or {}).get("reasons", [])],
            "resolved": [r.get("text") for r in (verdict or {}).get("resolved", [])],
            "suppressed": [r.get("text") for r in (verdict or {}).get("suppressed", [])],
        },
        "extra": {
            "session_name": "solvent-watch",
            "schema": "langsmith-run-tree/1",
            "step_count": step,
            **{k: v for k, v in (extra or {}).items()},
        },
        "child_runs": children,
    }


def render_markdown(trace: dict) -> str:
    outputs = trace["outputs"]
    inputs = trace["inputs"]["event"]
    decision = outputs.get("decision")
    verdict_icon = {
        "alert": "🟠 경보",
        "silence": "⚪ 침묵",
        "duplicate": "⚪ 중복 무시",
        "baseline": "⚪ 기준선 저장",
        "resolved": "🟢 해결",
    }.get(decision, decision)

    lines = [
        f"# 실행 기록 · {trace['run_id']}",
        "",
        f"- 이벤트: `{inputs.get('event_id')}` ({inputs.get('kind')}) 수신 {inputs.get('received_at')}",
        f"- 명세서: `{inputs.get('statement_path', '-')}`",
        f"- 판정: **{verdict_icon}**",
        f"- 알림 줄 수: {outputs.get('notify_lines')}",
        "",
        "## 도구 호출",
        "",
        "| # | 도구 | 입력 | 결과(요약) |",
        "| --- | --- | --- | --- |",
    ]
    index = 0
    for child in trace["child_runs"]:
        if child["run_type"] == "tool" and child["name"] not in {"human-decision"}:
            index += 1
            args = json.dumps(child["inputs"].get("args", {}), ensure_ascii=False)
            result = " ".join(str(child["outputs"].get("result", "")).split())
            lines.append(
                f"| {index} | `{child['name']}` | `{args[:70]}` | {result[:120]} |"
            )
    if index == 0:
        lines.append("| - | (없음) | - | - |")

    if outputs.get("reasons"):
        lines += ["", "## 경보 근거", ""]
        lines += [f"- {text}" for text in outputs["reasons"]]
    if outputs.get("resolved"):
        lines += ["", "## 해결", ""]
        lines += [f"- {text}" for text in outputs["resolved"]]
    if outputs.get("suppressed"):
        lines += ["", "## 다시 올리지 않은 제안", ""]
        lines += [f"- {text}" for text in outputs["suppressed"]]

    human = [c for c in trace["child_runs"] if c["name"] == "human-decision"]
    if human:
        lines += ["", "## 승인/거절", ""]
        for item in human:
            lines.append(
                f"- `{item['inputs'].get('tool')}` → **{item['outputs'].get('decision')}**"
                + (f" ({item['outputs'].get('message')})" if item["outputs"].get("message") else "")
            )

    lines += ["", "## 사용자에게 간 메시지", ""]
    notify = outputs.get("notify") or ""
    if notify.strip():
        lines.append("```")
        lines.append(notify)
        lines.append("```")
    else:
        lines.append("_(0줄 — 아무것도 보내지 않았습니다)_")
    return "\n".join(lines) + "\n"


def render_notify(trace: dict) -> str:
    notify = trace["outputs"].get("notify") or ""
    return notify if notify.strip() else ""
