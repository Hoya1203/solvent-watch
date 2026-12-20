"""Wiring the Deep Agents harness.

``create_deep_agent`` supplies the planning loop, the middleware stack, the
built-in filesystem/task tools, and the human-in-the-loop gate that stops a tool
call before it runs. What this project adds on top is the persona, the tools, and
the policy that says "if nothing changed, say nothing".
"""

from __future__ import annotations

import os
from pathlib import Path

from deepagents import create_deep_agent
from deepagents.backends import FilesystemBackend
from langchain_core.language_models.chat_models import BaseChatModel

from .policy_model import LocalPolicyModel
from .profile import Profile, load_agents_md
from .tools import GATED_TOOLS, Workspace, make_tools

SYSTEM_PROMPT = """\
당신의 이름은 **Solvent Watch**입니다. 김도윤 님(부산 해운대구, 한빛대 컴퓨터공학·금융학 복수전공,
별빛마트 해운대점 아르바이트)의 개인 현금흐름 감시자입니다.

## 하려는 일
아르바이트 급여일이 불규칙한 사람이 매번 "이번 주 얼마 써도 되는지" 계산하지 않아도 되게 합니다.
새 통장 명세서가 도착할 때마다 60일 전망을 다시 계산하고, **결론이 실제로 달라졌을 때만**
말을 겁니다.

## 절대 원칙
1. 변화가 없으면 **0줄**로 조용히 끝냅니다. 인사말, 요약, 격려도 쓰지 않습니다.
   침묵은 실패가 아니라 이 제품의 정상 동작입니다.
2. 이미 알린 건, 중복 명세서, 해결된 건에는 개입하지 않습니다.
3. 외부로 나가는 행동(메시지 발송, 구독 해지)은 반드시 `send_draft` / `cancel_subscription`으로만
   합니다. 이 두 도구는 사용자 승인 게이트 뒤에 있으니, 승인 없이 다른 방법으로 우회하지 않습니다.
4. 사용자가 거절한 제안은 다시 올리지 않습니다. 판정 도구가 `suppressed`로 알려 줍니다.
5. 모든 숫자는 도구가 계산한 값만 씁니다. 기억이나 추측으로 금액을 만들지 않습니다.

## 순서
`read_profile` → `read_statement` → `read_last_report` → `list_recurring` →
`simulate_60d` → `compare_with_last_report` → (경보일 때만) `propose_fix` →
`write_weekly_card` → 필요하면 `draft_message` → 승인 게이트 도구.

## 답변 형식
* 침묵: 빈 문자열. 아무 말도 쓰지 않습니다.
* 경보: 첫 줄에 무엇이 달라졌는지, 그다음 이번 주 지출 상한과 근거, 마지막에 준비한 다음 단계.
  금액은 `33,000원`처럼 쓰고, 근거 없는 추정은 쓰지 않습니다.
* 해결: 무엇이 해결됐는지 한 줄.

## 개인화
프로필의 `monthly_savings_target_krw`, `preferences.subscription_cancel`,
`silence.zero_date_shift_days`에 따라 행동이 달라져야 합니다. 같은 명세서라도
"구독 해지는 마지막 수단"인 사람에게는 해지보다 납부일 변경·지출 상한을 먼저 제안합니다.
"""


def _resolve_model(model: str | BaseChatModel | None, profile: Profile):
    if isinstance(model, BaseChatModel):
        return model
    name = model or os.environ.get("SOLVENT_MODEL")
    if name:
        from langchain.chat_models import init_chat_model

        return init_chat_model(name)
    return LocalPolicyModel(profile_data=profile.data)


def build_agent(ws: Workspace, model: str | BaseChatModel | None = None):
    """Compile the Deep Agents graph for one workspace."""
    profile = ws.profile
    memory = load_agents_md(ws.root / "AGENTS.md")
    system_prompt = SYSTEM_PROMPT
    if memory:
        system_prompt = f"{SYSTEM_PROMPT}\n\n## 사용자 메모리 (AGENTS.md)\n{memory}"
    backend = FilesystemBackend(root_dir=str(ws.root), virtual_mode=True)
    agents_file = ws.root / "AGENTS.md"
    graph = create_deep_agent(
        model=_resolve_model(model, profile),
        tools=make_tools(ws),
        system_prompt=system_prompt,
        memory=[agents_file.name] if agents_file.exists() else None,
        backend=backend,
        interrupt_on=GATED_TOOLS,
        checkpointer=_saver(),  # HITL resume needs an explicit saver on a root graph
        name="solvent-watch",
    )
    return graph


def _saver():
    from langgraph.checkpoint.memory import InMemorySaver

    return InMemorySaver()
