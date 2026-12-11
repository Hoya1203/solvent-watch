"""A deterministic planner model, so the harness runs without an API key.

Why this exists
---------------
The hackathon judges may not have (or want to spend) an Anthropic/OpenAI key, and
a personal cash-flow agent must be reproducible: the same statement has to produce
the same decision on a judge's machine as in the recorded trace. So the shipped
default is a local tool-use policy wrapped as a LangChain chat model:

* the *tools* do all the arithmetic (parse, recurring detection, simulation, gate);
* this model only decides **which tool to call next** and **whether to speak**,
  reading the JSON each tool returned;
* it runs inside the real ``create_deep_agent`` graph, so the middleware,
  ``interrupt_on`` approval gate and trace are the genuine Deep Agents ones.

Set ``SOLVENT_MODEL`` (e.g. ``anthropic:claude-sonnet-4-5``) and the matching API
key and ``build_agent`` uses a real LLM through exactly the same tools and graph.
The local model is not a stub that replays a script: it branches on the verdict,
on the profile's preference order and on the user's recorded refusals.
"""

from __future__ import annotations

import json
from typing import Any, ClassVar, List, Optional, Sequence

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from .profile import Profile
from .util import krw

_ORDER = [
    "read_profile",
    "read_statement",
    "read_last_report",
    "list_recurring",
    "simulate_60d",
    "compare_with_last_report",
    "propose_fix",
    "write_weekly_card",
    "draft_message",
    "send_draft",
    "cancel_subscription",
]


def compose_message(verdict: dict, results: dict, pending: list | None = None) -> str:
    """The message a person actually receives, built from the numbers they saw."""
    pending = pending or []
    reasons = [item["text"] for item in verdict.get("reasons", [])]
    resolved = [item["text"] for item in verdict.get("resolved", [])]
    simulate = results.get("simulate_60d") or {}
    proposals = results.get("propose_fix") or {}
    chosen = proposals.get("chosen") or []
    sent = results.get("send_draft") or {}
    cancelled = results.get("cancel_subscription") or {}
    rejected_tools = {
        name for name, value in results.items() if isinstance(value, dict) and value.get("__rejected__")
    }

    out: list[str] = []
    if reasons:
        out.append("[Solvent Watch] " + reasons[0])
        out.extend(f"· {text}" for text in reasons[1:])
    elif resolved:
        out.append("[Solvent Watch] " + resolved[0])
        out.extend(f"· {text}" for text in resolved[1:])

    if simulate:
        out.append("")
        out.append(
            f"이번 주 지출 상한 {krw(simulate.get('safe_to_spend_7d', 0))} · "
            f"60일 뒤 중간값 잔고 {krw(simulate.get('p50_end', 0))}"
        )

    def rejected_for(kind: str) -> bool:
        return (kind in {"cancel"} and "cancel_subscription" in rejected_tools) or (
            kind == "bill_date_shift" and "send_draft" in rejected_tools
        )

    actions = [action for action in chosen if not rejected_for(action.get("kind"))]
    if actions:
        out.append("")
        out.append("준비한 다음 단계")
        for action in actions:
            out.append(f"· {action.get('description')} — {action.get('cost_note')}")
    if pending:
        names = ", ".join(str(item.get("tool")) for item in pending)
        out.append("")
        out.append("초안을 만들어 두었습니다. 보낼까요? 승인하시면 발송합니다.")
    if sent.get("sent"):
        out.append("")
        out.append(f"보냈습니다: {sent.get('to')} · {sent.get('subject')} (영수증 {sent.get('receipt_id')})")
    if cancelled.get("cancelled"):
        out.append("")
        out.append(f"해지 요청을 보냈습니다: {cancelled.get('merchant')} (영수증 {cancelled.get('receipt_id')})")
    if "send_draft" in rejected_tools:
        out.append("")
        out.append("초안은 보내지 않았습니다. 필요하실 때 말씀해 주세요.")
    if "cancel_subscription" in rejected_tools:
        out.append("")
        out.append("해지는 접었습니다. 이 건은 다시 꺼내지 않습니다.")
    elif rejected_tools:
        out.append("")
        out.append("거절하신 제안은 다시 올리지 않습니다.")

    suppressed = verdict.get("suppressed") or []
    if suppressed:
        out.append("")
        out.extend(item["text"] for item in suppressed[:1])

    if not actions and not sent.get("sent") and not pending:
        out.append("")
        out.append("지금은 카드만 남겼습니다.")
    return "\n".join(out)


def _parse_json(text: Any) -> Any:
    if isinstance(text, dict):
        return text
    try:
        return json.loads(str(text))
    except Exception:
        return None


def _event_of(messages: Sequence[BaseMessage]) -> dict:
    for message in messages:
        if message.type == "human":
            payload = _parse_json(message.content)
            if isinstance(payload, dict) and "event_id" in payload:
                return payload
    return {}


def tool_results(messages: Sequence[BaseMessage]) -> dict[str, Any]:
    """Last successful (and last raw) result per tool name, plus the call order."""
    results: dict[str, Any] = {}
    for message in messages:
        if message.type != "tool":
            continue
        name = getattr(message, "name", "") or ""
        content = message.content
        if isinstance(content, list):
            content = " ".join(str(part) for part in content)
        if "User rejected" in str(content):
            results[name] = {"__rejected__": True, "message": str(content)}
            continue
        parsed = _parse_json(content)
        if parsed is not None:
            results[name] = parsed
    return results


def _call_order(messages: Sequence[BaseMessage]) -> list[str]:
    order = []
    for message in messages:
        if message.type == "ai":
            for call in getattr(message, "tool_calls", []) or []:
                order.append(call.get("name", ""))
    return order


class LocalPolicyModel(BaseChatModel):
    """Tool-use policy as a chat model (see module docstring)."""

    role: str = "planner"
    profile_data: Optional[dict] = None
    tool_names: ClassVar[set[str]] = set()

    @property
    def _llm_type(self) -> str:
        return "solvent-watch-local-policy"

    def bind_tools(self, tools: Any, **kwargs: Any) -> "LocalPolicyModel":
        names = set()
        for item in tools or []:
            names.add(getattr(item, "name", None) or (item.get("name") if isinstance(item, dict) else ""))
        LocalPolicyModel.tool_names = names
        return self

    # ------------------------------------------------------------------ helpers
    def _call(self, name: str, args: dict, index: int) -> AIMessage:
        return AIMessage(
            content="",
            tool_calls=[{"name": name, "args": args, "id": f"call-{self.role}-{index}"}],
        )

    def _profile(self) -> Profile:
        from .profile import DEFAULTS, _merge

        return Profile(data=_merge(DEFAULTS, self.profile_data or {}), source="<runtime>")

    # ------------------------------------------------------------------ decision
    def decide(self, messages: List[BaseMessage]) -> AIMessage:
        event = _event_of(messages)
        results = tool_results(messages)
        order = _call_order(messages)
        path = event.get("statement_path", "")
        kind = event.get("kind", "statement")
        turn = len(order)

        def called(name: str) -> bool:
            return name in results

        def next_step() -> AIMessage:
            if not called("read_profile"):
                return self._call("read_profile", {}, turn)
            if kind == "approval":
                draft_id = event.get("draft_id", "")
                if not called("send_draft") and not called("cancel_subscription"):
                    if event.get("action") == "cancel":
                        return self._call(
                            "cancel_subscription",
                            {
                                "target_key": event.get("target_key", ""),
                                "merchant": event.get("merchant", ""),
                                "reason": event.get("reason", "현금흐름 위험"),
                            },
                            turn,
                        )
                    return self._call("send_draft", {"draft_id": draft_id}, turn)
                return self._finish(messages, results, event)
            if not called("read_statement"):
                return self._call("read_statement", {"path": path}, turn)
            if not called("read_last_report"):
                return self._call("read_last_report", {}, turn)
            if not called("list_recurring"):
                return self._call("list_recurring", {"path": path}, turn)
            if not called("simulate_60d"):
                return self._call("simulate_60d", {"path": path}, turn)
            if not called("compare_with_last_report"):
                return self._call("compare_with_last_report", {"path": path}, turn)

            verdict = results.get("compare_with_last_report") or {}
            decision = verdict.get("decision")
            if decision in {"silence", "duplicate", "baseline"}:
                return self._finish(messages, results, event)
            if decision == "resolved":
                return AIMessage(content=self._resolved_text(verdict))
            if not called("propose_fix"):
                return self._call("propose_fix", {"path": path}, turn)
            proposals = results.get("propose_fix") or {}
            chosen = proposals.get("chosen") or []

            if not called("write_weekly_card"):
                return self._call("write_weekly_card", {}, turn)

            if not chosen:
                return self._finish(messages, results, event)

            action = chosen[0]
            action_kind = action.get("kind")
            if action_kind == "bill_date_shift":
                draft = results.get("draft_message") or {}
                if not called("draft_message"):
                    body = self._draft_bill_shift(action, verdict)
                    return self._call("draft_message", body, turn)
                if not called("send_draft") and draft.get("draft_id"):
                    return self._call("send_draft", {"draft_id": draft["draft_id"]}, turn)
                return self._finish(messages, results, event)
            if action_kind == "cancel":
                if not called("cancel_subscription"):
                    return self._call(
                        "cancel_subscription",
                        {
                            "target_key": action.get("target_key", action.get("target_name", "")),
                            "merchant": action.get("target_name", ""),
                            "reason": action.get("description", ""),
                        },
                        turn,
                    )
                return self._finish(messages, results, event)
            # spending_cap / plan_downgrade: a local card is the whole action.
            return self._finish(messages, results, event)

        if turn > 40:  # a hard stop so a policy bug can never loop forever
            return AIMessage(content=self._fallback_text(results))
        return next_step()

    # ---------------------------------------------------------------- text bits
    def _draft_bill_shift(self, action: dict, verdict: dict) -> dict:
        profile = self._profile()
        effect = action.get("effect", {})
        name = action.get("target_name", "고정 청구")
        before = effect.get("zero_in_days_before")
        after = effect.get("zero_in_days_after")
        if before is None:
            risk = f"그렇게 하면 60일 전망에서 0원에 닿는 날이 {after}일 뒤로 미뤄집니다"
        else:
            risk = f"그렇게 하면 같은 금액을 내고도 0원에 닿는 날이 {before}일 → {after}일로 {effect.get('days_gained')}일 늦춰집니다"
        return {
            "kind": "bill_date_shift",
            "target_key": action.get("target_key", name),
            "to": f"{name} 고객센터 1:1 문의",
            "subject": f"{name} 납부일 변경 요청",
            "body": (
                f"안녕하세요. {profile.name}입니다.\n\n"
                f"{name} 납부일을 {action.get('from_date')}에서 {action.get('to_date')}로 바꿔 주실 수 있을까요?\n\n"
                f"제 소득이 매달 6일과 21일 전후로 두 번 들어옵니다. 지금 납부일은 급여가 들어오기 전 주에 걸려, "
                f"60일 전망에서 잔고가 0원까지 내려가는 날이 생깁니다. {risk}.\n\n"
                f"금액이나 요금제 변경은 원하지 않고, 납부일만 조정 부탁드립니다.\n\n"
                f"감사합니다.\n{profile.name}"
            ),
        }

    def _resolved_text(self, verdict: dict) -> str:
        lines = [item["text"] for item in verdict.get("resolved", [])]
        if not lines:
            return ""
        return "[Solvent Watch] " + "\n· ".join(lines)

    def _fallback_text(self, results: dict) -> str:
        verdict = results.get("compare_with_last_report") or {}
        return "\n".join(verdict.get("lines", []))

    def _finish(self, messages: List[BaseMessage], results: dict, event: dict) -> AIMessage:
        verdict = results.get("compare_with_last_report") or {}
        decision = verdict.get("decision")
        if event.get("kind") == "approval":
            sent = results.get("send_draft") or {}
            cancelled = results.get("cancel_subscription") or {}
            rejected = [name for name, value in results.items() if isinstance(value, dict) and value.get("__rejected__")]
            if sent.get("sent"):
                return AIMessage(
                    content=f"보냈습니다: {sent.get('to')} · {sent.get('subject')}\n영수증 {sent.get('receipt_id')}"
                )
            if cancelled.get("cancelled"):
                return AIMessage(content=f"해지 요청을 보냈습니다: {cancelled.get('merchant')} (영수증 {cancelled.get('receipt_id')})")
            if rejected:
                return AIMessage(content="승인하지 않으셔서 아무것도 보내지 않았습니다. 다음 명세서에서 다시 판단합니다.")
            return AIMessage(content="")
        if decision in {"silence", "duplicate", "baseline"}:
            return AIMessage(content="")
        if decision == "resolved":
            return AIMessage(content=self._resolved_text(verdict))
        return AIMessage(content=compose_message(verdict, results))

    # ------------------------------------------------------------- LangChain API
    def _generate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> ChatResult:
        message = self.decide(messages)
        return ChatResult(generations=[ChatGeneration(message=message)])
