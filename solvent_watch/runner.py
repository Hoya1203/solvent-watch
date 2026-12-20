"""The event receiver.

One event in, one run out. An event is a small JSON file dropped into ``events/``:
a statement landing in the inbox, or a user's answer to a pending approval. This
is the "로컬 이벤트 재생" the hackathon rules accept as equivalent to a live
integration, and it makes every recorded trace reproducible byte for byte.

An interrupt (approval request) is *not* auto-approved. The event file carries the
person's answer; if it carries none, the run stops at the gate and reports the
pending request, exactly as it would wait for a human.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from langchain_core.messages import HumanMessage
from langgraph.types import Command

from .agent import build_agent
from .profile import Profile, load_profile
from .store import Store
from .tools import Workspace
from .trace import build_trace, render_markdown, render_notify
from .util import sha256_text


@dataclass
class RunOutcome:
    run_id: str
    event: dict
    decision: str
    notify: str
    verdict: dict | None
    trace: dict
    directory: Path
    messages: list = field(default_factory=list)
    pending: list = field(default_factory=list)
    decisions: list = field(default_factory=list)

    @property
    def notify_lines(self) -> int:
        return len([line for line in self.notify.splitlines() if line.strip()])


def _load_event(event: dict | str | Path) -> dict:
    if isinstance(event, dict):
        return dict(event)
    path = Path(event)
    return json.loads(path.read_text(encoding="utf-8"))


def _parse_tool_json(message: Any) -> dict | None:
    content = message.content
    if isinstance(content, list):
        content = " ".join(str(part) for part in content)
    try:
        parsed = json.loads(str(content))
    except Exception:
        return None
    return parsed if isinstance(parsed, dict) else None


class Runner:
    def __init__(
        self,
        root: str | Path,
        *,
        profile_path: str | Path | None = None,
        model: str | None = None,
        runs_dir: str | Path | None = None,
        base_dir: str | Path | None = None,
    ):
        self.root = Path(root)
        self.base_dir = Path(base_dir) if base_dir else self.root
        self.store = Store(self.root)
        self.profile_path = profile_path or (self.base_dir / "profile.json")
        self.profile: Profile = load_profile(self.profile_path)
        self.model = model
        self.runs_dir = Path(runs_dir) if runs_dir else (self.base_dir / "runs")
        self.runs_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ helpers
    def _rel(self, value) -> str:
        try:
            return str(Path(value).resolve().relative_to(self.base_dir.resolve()))
        except (ValueError, TypeError):
            return str(value)

    def _resolve_path(self, value: str) -> str:
        path = Path(value)
        if path.is_absolute():
            return str(path)
        for candidate in (self.base_dir / path, self.root / path):
            if candidate.exists():
                return str(candidate)
        return str(self.base_dir / path)

    def _signature_for(self, request: dict) -> str:
        args = request.get("args", {}) or {}
        name = request.get("name")
        if name == "send_draft":
            draft = self.store.get_draft(args.get("draft_id", ""))
            if draft:
                return draft.get("signature", f"send:{args.get('draft_id')}")
            return f"send:{args.get('draft_id')}"
        if name == "cancel_subscription":
            return f"cancel:{args.get('target_key', '')}"
        return f"{name}:{json.dumps(args, ensure_ascii=False, sort_keys=True)}"

    def _decision_for(self, event: dict, request: dict) -> dict | None:
        specs = event.get("decisions") or []
        for spec in specs:
            if spec.get("tool") == request.get("name"):
                return spec
        return None

    # --------------------------------------------------------------------- run
    def run_event(self, event: dict | str | Path) -> RunOutcome:
        event = _load_event(event)
        received = event.get("received_at") or datetime.now(timezone.utc).isoformat(timespec="seconds")
        if "statement_path" in event and event["statement_path"]:
            event["statement_path"] = self._resolve_path(event["statement_path"])
        run_id = event.get("run_id") or f"{event['event_id']}-{event.get('kind', 'event')}"
        started = _parse_time(received)

        ws = Workspace(
            base_dir=self.base_dir,
            root=self.root,
            store=self.store,
            profile=self.profile,
            event=event,
            at=received,
            run_id=run_id,
        )
        graph = build_agent(ws, model=self.model)
        # LangSmith reads run_name / tags / metadata from this config when
        # LANGCHAIN_TRACING_V2=true and LANGSMITH_API_KEY are set, so the same
        # run is findable by event id and run id in the LangSmith UI.
        config = {
            "configurable": {"thread_id": run_id},
            "recursion_limit": 80,
            "run_name": f"solvent-watch/{run_id}",
            "tags": ["solvent-watch", str(event.get("kind") or "event")],
            "metadata": {
                "event_id": event.get("event_id"),
                "run_id": run_id,
                "as_of": event.get("as_of"),
                "model": self.model or "local-policy",
            },
        }

        payload = {
            key: value
            for key, value in event.items()
            if key in {"event_id", "kind", "received_at", "as_of", "statement_path", "note", "draft_id", "action", "target_key", "merchant", "reason"}
        }
        if payload.get("statement_path"):
            try:
                payload["statement_path"] = str(
                    Path(payload["statement_path"]).resolve().relative_to(self.base_dir.resolve())
                )
            except ValueError:
                pass
        state = graph.invoke(
            {"messages": [HumanMessage(content=json.dumps(payload, ensure_ascii=False))]}, config
        )
        human_decisions: list[dict] = []
        pending: list[dict] = []

        while state.get("__interrupt__"):
            interrupt = state["__interrupt__"][0]
            requests = (interrupt.value or {}).get("action_requests", [])
            responses = []
            deferred = False
            for request in requests:
                spec = self._decision_for(event, request)
                signature = self._signature_for(request)
                if spec is None:
                    deferred = True
                    pending.append(
                        {
                            "tool": request.get("name"),
                            "args": request.get("args"),
                            "signature": signature,
                            "status": "pending",
                        }
                    )
                    continue
                status = "approved" if spec.get("decision") == "approve" else "rejected"
                message = spec.get("message", "")
                human_decisions.append(
                    {
                        "tool": request.get("name"),
                        "args": request.get("args"),
                        "decision": spec.get("decision"),
                        "message": message,
                        "signature": signature,
                    }
                )
                self.store.record_decision(
                    signature=signature,
                    status=status,
                    message=message,
                    run_id=run_id,
                    at=received,
                    detail={"tool": request.get("name"), "args": request.get("args")},
                )
                if status == "approved":
                    responses.append({"type": "approve"})
                else:
                    responses.append({"type": "reject", "message": message or "사용자가 거절했습니다."})
            if deferred or not responses:
                break
            state = graph.invoke(Command(resume={"decisions": responses}), config)

        messages = list(state.get("messages", []))
        verdict = None
        for message in messages:
            if getattr(message, "type", "") == "tool" and getattr(message, "name", "") == "compare_with_last_report":
                parsed = _parse_tool_json(message)
                if parsed and "decision" in parsed:
                    verdict = parsed
        notify = ""
        for message in reversed(messages):
            if getattr(message, "type", "") != "ai":
                continue
            if getattr(message, "tool_calls", None):
                continue
            content = message.content
            if isinstance(content, list):
                content = " ".join(str(part) for part in content)
            notify = str(content).strip()
            break

        if not notify and verdict and (pending or verdict.get("decision") in {"alert", "resolved"}):
            from .policy_model import compose_message, tool_results

            notify = compose_message(verdict, tool_results(messages), pending)

        decision = (verdict or {}).get("decision")
        if decision is None:
            if any(item.get("decision") == "approve" for item in human_decisions):
                decision = "approved"
            elif human_decisions:
                decision = "rejected"
            elif pending:
                decision = "pending"
            else:
                decision = "noop"

        report = ws.current_report
        if report:
            self.store.mark_processed(report["statement"]["fingerprint"], report["report_id"])
            if decision in {"alert", "resolved", "baseline"}:
                self.store.mark_notified(report)

        ended = _parse_time(received) + timedelta(seconds=max(3, len(messages)))
        trace = build_trace(
            run_id=run_id,
            name=f"solvent-watch/{run_id}",
            event=payload,
            messages=messages,
            verdict=verdict,
            decision=decision,
            notify=notify,
            started_at=started,
            ended_at=ended,
            decisions=human_decisions,
            extra={
                "event_kind": event.get("kind"),
                "profile": self._rel(self.profile_path),
                "pending_approvals": pending,
                "artifacts": event.get("_artifacts", []),
                "statement_fingerprint": (report or {}).get("statement", {}).get("fingerprint"),
                "model": self.model or "local-policy",
            },
        )

        directory = self.runs_dir / run_id
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "trace.json").write_text(json.dumps(trace, ensure_ascii=False, indent=2), encoding="utf-8")
        (directory / "trace.md").write_text(render_markdown(trace), encoding="utf-8")
        (directory / "notify.md").write_text(render_notify(trace), encoding="utf-8")
        (directory / "event.json").write_text(
            json.dumps(_relative_event(event, self.base_dir), ensure_ascii=False, indent=2), encoding="utf-8"
        )

        return RunOutcome(
            run_id=run_id,
            event=event,
            decision=decision,
            notify=notify,
            verdict=verdict,
            trace=trace,
            directory=directory,
            messages=messages,
            pending=pending,
            decisions=human_decisions,
        )


def _relative_event(event: dict, base_dir: Path) -> dict:
    """Keep recorded events free of machine-specific absolute paths."""
    out = {key: value for key, value in event.items() if not key.startswith("_")}
    path = out.get("statement_path")
    if path:
        try:
            out["statement_path"] = str(Path(path).resolve().relative_to(Path(base_dir).resolve()))
        except ValueError:
            pass
    return out


def _parse_time(text: str) -> datetime:
    value = text.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return datetime.now(timezone.utc)


def fingerprint_file(path: str | Path) -> str:
    return sha256_text(Path(path).read_text(encoding="utf-8"))


def copy_run(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
