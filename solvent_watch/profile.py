"""The user profile: the one thing that makes the same statement produce a
different, appropriate action for a different person.

Two sources, both on disk so a judge can edit them and watch behaviour change:

* ``profile.json`` — numbers the gate and planner read (savings target, how many
  days of slip counts as news, which actions the person prefers).
* ``AGENTS.md`` — the same person in words, loaded into the Deep Agents system
  prompt as memory so the agent's reasoning is about *this* student.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULTS: dict[str, Any] = {
    "name": "사용자",
    "monthly_savings_target_krw": 0,
    "income": {"payday_window": [1, 28], "reliability": 0.85},
    "preferences": {
        "subscription_cancel": "last_resort",  # or "allowed"
        "ranked_actions": ["bill_date_shift", "spending_cap", "plan_downgrade", "cancel"],
        "max_actions_per_alert": 2,
        "weekly_cap_floor_krw": 70000,
    },
    "silence": {
        "zero_date_shift_days": 3,
        "min_price_increase_krw": 1000,
        "min_price_increase_pct": 0.03,
        "alert_on_savings_goal": True,
    },
    "channel": {"email": "", "quiet_hours": [23, 7]},
}


def _merge(base: dict, override: dict) -> dict:
    out = {k: (dict(v) if isinstance(v, dict) else v) for k, v in base.items()}
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


@dataclass
class Profile:
    data: dict = field(default_factory=dict)
    source: str = "<defaults>"

    # -- convenience accessors -------------------------------------------------
    @property
    def name(self) -> str:
        return self.data.get("name", "사용자")

    @property
    def savings_target(self) -> int:
        return int(self.data.get("monthly_savings_target_krw", 0))

    @property
    def silence(self) -> dict:
        return self.data.get("silence", {})

    @property
    def preferences(self) -> dict:
        return self.data.get("preferences", {})

    @property
    def income(self) -> dict:
        return self.data.get("income", {})

    @property
    def zero_date_shift_days(self) -> int:
        return int(self.silence.get("zero_date_shift_days", 3))

    @property
    def cancel_policy(self) -> str:
        return str(self.preferences.get("subscription_cancel", "last_resort"))

    @property
    def ranked_actions(self) -> list[str]:
        return list(self.preferences.get("ranked_actions", DEFAULTS["preferences"]["ranked_actions"]))

    def action_rank(self, kind: str) -> int:
        order = self.ranked_actions
        return order.index(kind) if kind in order else len(order)

    def as_dict(self) -> dict:
        return {"source": self.source, **self.data}

    def changelog(self) -> list[str]:
        """The knobs that actually change behaviour, for the docs and the demo."""
        return [
            f"월 저축 목표 {self.savings_target:,}원",
            f"구독 해지 정책: {self.cancel_policy}",
            f"침묵 기준: 0원 도달일 {self.zero_date_shift_days}일 이상 앞당겨질 때",
            f"행동 우선순위: {' > '.join(self.ranked_actions)}",
            f"소득 신뢰도: {self.income.get('reliability')}",
        ]


def load_profile(path: str | Path | None = None) -> Profile:
    if path is None:
        default = Path(__file__).resolve().parent.parent / "profile.json"
        path = default if default.exists() else None
    if path is None:
        return Profile(data=_merge(DEFAULTS, {}), source="<defaults>")
    path = Path(path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    return Profile(data=_merge(DEFAULTS, raw), source=str(path))


def load_agents_md(path: str | Path | None = None) -> str:
    if path is None:
        path = Path(__file__).resolve().parent.parent / "AGENTS.md"
    path = Path(path)
    return path.read_text(encoding="utf-8") if path.exists() else ""
