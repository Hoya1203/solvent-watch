"""Searching for the cheapest change that actually fixes the forecast.

Solvent v1's "fix it" view searched cancelling bills and moving invoice dates,
using common random numbers so a before/after difference is the change and not
the noise. The planner here does the same search server-side, then applies the
two things that make it *this person's* answer:

1. **Preference order.** For someone who told us "구독 해지는 마지막 수단",
   납부일 조정 comes before 해지 even when 해지 would work slightly better.
2. **The weekly floor.** A profile that says "I can't go below 70,000원 a week"
   removes spending-cap proposals that would require it. When the deficit is
   structural, that is exactly when a cancellation becomes the honest question.
"""

from __future__ import annotations

from .forecast import forecast, make_draw_bank
from .ledger import Ledger
from .profile import Profile
from .util import krw, to_day


def _days_gained(before_in: int | None, after_in: int | None, horizon: int) -> int:
    """How many more days until the 0원 date (never reaching it counts as horizon)."""
    before = horizon if before_in is None else before_in
    after = horizon if after_in is None else after_in
    return max(0, after - before)


def _candidate(
    *,
    kind: str,
    target_id: str | None,
    target_key: str | None,
    target_name: str,
    description: str,
    effect: dict,
    cost_note: str,
    signature: str,
    extra: dict | None = None,
) -> dict:
    payload = {
        "kind": kind,
        "target_id": target_id,
        "target_key": target_key,
        "target_name": target_name,
        "description": description,
        "cost_note": cost_note,
        "signature": signature,
        "effect": effect,
    }
    payload.update(extra or {})
    return payload


def propose(
    ledger: Ledger,
    profile: Profile,
    base: dict,
    *,
    rejected: set[str] | None = None,
    cancel_blocked: bool = False,
) -> dict:
    rejected = rejected or set()
    paths, horizon, seed = base["paths"], base["horizon_days"], base["seed"]
    channels = 2 + 4 * max(1, len(ledger.income.get("streams", [])))
    draws = make_draw_bank(paths, horizon, channels, seed)
    start = base["start"]
    base_in = base.get("p10_zero_in_days")
    base_end = base["p50_end"]

    candidates: list[dict] = []
    bills = [b for b in ledger.recurring if b["sign"] == "out" and b["committed"]]
    income_offsets = sorted(
        to_day(stream["next_due_date"]) - to_day(start) for stream in ledger.income.get("streams", [])
    )
    next_payday = income_offsets[0] if income_offsets else 5

    def run(**kwargs) -> dict:
        return forecast(
            ledger,
            profile=profile.data,
            paths=paths,
            horizon=horizon,
            seed=seed,
            draws=draws,
            **kwargs,
        )

    # 1. Move a bill's due date so it lands after a payday -----------------------
    #    Only bills whose provider actually takes a date request (통신·헬스·월세);
    #    a streaming plan's billing date is not something you can ask to change.
    SHIFTABLE = {"utilities", "health", "housing"}
    best_shift: dict[str, dict] = {}
    for bill in [b for b in bills if b["category"] in SHIFTABLE]:
        # One week is what a person can realistically ask for ("다음 달부터 12일로
        # 해주세요"). Asking to move a bill by a fortnight reads as a bigger favour.
        for shift_days in (7,):
            result = run(bill_shifts={bill["id"]: shift_days})
            gained = _days_gained(base_in, result["p10_zero_in_days"], horizon)
            if gained <= 0:
                continue
            previous = best_shift.get(bill["id"])
            better = previous is None or gained > previous["effect"]["days_gained"] or (
                gained == previous["effect"]["days_gained"] and shift_days < previous["shift_days"]
            )
            if better:
                best_shift[bill["id"]] = _candidate(
                    kind="bill_date_shift",
                    target_id=bill["id"],
                    target_key=bill["key"],
                    target_name=bill["name"],
                    description=(
                        f"{bill['name']} 납부일을 {shift_days}일 뒤({bill['day_of_month']}일 → "
                        f"{((bill['day_of_month'] + shift_days - 1) % 28) + 1}일)로 옮겨 급여 입금 뒤로 보냅니다."
                    ),
                    effect={
                        "days_gained": gained,
                        "zero_in_days_before": base_in,
                        "zero_in_days_after": result["p10_zero_in_days"],
                        "zero_date_after": result["p10_zero_date"],
                        "p50_end_delta": result["p50_end"] - base_end,
                        "monthly_amount": bill["amount"],
                    },
                    cost_note="금액·요금제 변경 없음 (같은 금액을 며칠 늦게 냅니다)",
                    signature=f"bill_date_shift:{bill['key']}",
                    extra={
                        "from_date": f"매월 {bill['day_of_month']}일",
                        "to_date": f"매월 {((bill['day_of_month'] + shift_days - 1) % 28) + 1}일",
                        "shift_days": shift_days,
                    },
                )
    candidates.extend(best_shift.values())

    # 2. Weekly discretionary cap — never below the profile's floor -------------
    daily = ledger.spend.get("overall_daily", 0) or 0
    floor_weekly = float(profile.preferences.get("weekly_cap_floor_krw", 0) or 0)
    current_weekly = daily * 7
    for cut in (0.15, 0.3):
        new_weekly = current_weekly * (1 - cut)
        if floor_weekly and new_weekly < floor_weekly:
            continue  # the person said they cannot live below this
        result = run(daily_extra=-daily * cut)
        gained = _days_gained(base_in, result["p10_zero_in_days"], horizon)
        if gained <= 0:
            continue
        weekly_cut = round(daily * cut * 7 / 1000) * 1000
        candidates.append(
            _candidate(
                kind="spending_cap",
                target_id=None,
                target_key=None,
                target_name="이번 주 지출 상한",
                description=f"변동 지출을 {int(cut * 100)}% 줄여 주당 {weekly_cut:,}원 덜 쓰기.",
                effect={
                    "days_gained": gained,
                    "zero_in_days_before": base_in,
                    "zero_in_days_after": result["p10_zero_in_days"],
                    "zero_date_after": result["p10_zero_date"],
                    "p50_end_delta": result["p50_end"] - base_end,
                    "weekly_cut_krw": weekly_cut,
                },
                cost_note="오늘부터 바로 가능, 밖에서 사먹는 횟수를 줄이는 쪽",
                signature=f"spending_cap:{int(cut * 100)}",
            )
        )

    # 3. Downgrade a subscription-shaped bill -----------------------------------
    for bill in bills:
        if bill["category"] not in {"subscription", "health", "utilities"}:
            continue
        result = run(actions={"reduced": {bill["id"]: 0.5}})
        gained = _days_gained(base_in, result["p10_zero_in_days"], horizon)
        if gained > 0:
            candidates.append(
                _candidate(
                    kind="plan_downgrade",
                    target_id=bill["id"],
                    target_key=bill["key"],
                    target_name=bill["name"],
                    description=f"{bill['name']} 요금제를 절반 금액으로 낮춥니다.",
                    effect={
                        "days_gained": gained,
                        "zero_in_days_before": base_in,
                        "zero_in_days_after": result["p10_zero_in_days"],
                        "zero_date_after": result["p10_zero_date"],
                        "p50_end_delta": result["p50_end"] - base_end,
                        "monthly_amount": bill["amount"],
                    },
                    cost_note="기능이 줄어듭니다",
                    signature=f"plan_downgrade:{bill['key']}",
                )
            )

    # 4. Cancel a subscription (or a charge not yet a confirmed rhythm) ---------
    cancel_targets = [
        {"id": bill["id"], "key": bill["key"], "name": bill["name"], "amount": bill["amount"]}
        for bill in bills
        if bill["category"] in {"subscription", "health"}
    ]
    cancel_targets += [
        {"id": None, "key": item["key"], "name": item["name"], "amount": item["amount"]}
        for item in ledger.suspected_new
    ]
    for target in cancel_targets:
        if target["id"] is not None:
            result = run(actions={"cancelled": [target["id"]]})
        else:
            # A single observed charge has no series to cancel in the ledger; take
            # it out of the discretionary pool it is currently spread across.
            result = run(daily_extra=-target["amount"] / 30.44)
        gained = _days_gained(base_in, result["p10_zero_in_days"], horizon)
        if gained <= 0:
            continue
        candidates.append(
            _candidate(
                kind="cancel",
                target_id=target["id"],
                target_key=target["key"],
                target_name=target["name"],
                description=f"{target['name']} 정기결제를 해지합니다.",
                effect={
                    "days_gained": gained,
                    "zero_in_days_before": base_in,
                    "zero_in_days_after": result["p10_zero_in_days"],
                    "zero_date_after": result["p10_zero_date"],
                    "p50_end_delta": result["p50_end"] - base_end,
                    "monthly_amount": target["amount"],
                },
                cost_note="쓰던 서비스를 잃습니다",
                signature=f"cancel:{target['key']}",
            )
        )

    # A refused proposal never comes back --------------------------------------
    for candidate in candidates:
        candidate["suppressed"] = candidate["signature"] in rejected
        if cancel_blocked and candidate["kind"] == "cancel":
            candidate["suppressed"] = True
    usable = [c for c in candidates if not c["suppressed"]]
    # The weekly cap is delivered as the card in every alert, so the "next step"
    # list only carries fixes that end something rather than ration it.
    structural = [c for c in usable if c["kind"] in {"bill_date_shift", "plan_downgrade"}]
    caps = [c for c in usable if c["kind"] == "spending_cap"]
    gentles = sorted(
        structural or caps,
        key=lambda c: (-c["effect"]["days_gained"], profile.action_rank(c["kind"])),
    )
    if structural and caps:
        gentles = gentles + sorted(caps, key=lambda c: -c["effect"]["days_gained"])
    cancels = sorted(
        [c for c in usable if c["kind"] == "cancel"],
        key=lambda c: -c["effect"]["days_gained"],
    )
    best_gentle = gentles[0] if gentles else None
    best_cancel = cancels[0] if cancels else None

    chosen: list[dict] = []
    threshold = profile.zero_date_shift_days
    prob = base.get("prob_touch_zero", 0)
    imminent = (base_in is not None and base_in <= 14) or prob >= 0.75
    if best_cancel and profile.cancel_policy != "last_resort":
        chosen.append(best_cancel)
    elif best_cancel and profile.cancel_policy == "last_resort":
        # A cancellation is never an action for this person; it becomes a question
        # only when the danger is close enough (2 weeks / 75%) that they deserve to
        # be asked once whether they would give something up.
        if imminent:
            chosen.append(best_cancel)
            chosen[0]["ask_reason"] = "위험이 2주 안이거나 확률 75% 이상이라 한 번 여쭙습니다"

    limit = int(profile.preferences.get("max_actions_per_alert", 2))
    for candidate in gentles:
        if len(chosen) >= limit:
            break
        if candidate["kind"] in {c["kind"] for c in chosen} and candidate["kind"] != "bill_date_shift":
            continue
        chosen.append(candidate)

    return {
        "start": start,
        "baseline": {
            "p10_zero_date": base.get("p10_zero_date"),
            "p10_zero_in_days": base_in,
            "p50_end": base_end,
            "safe_to_spend_7d": base["safe_to_spend_7d"],
        },
        "candidates": candidates,
        "chosen": chosen,
        "suppressed": [c for c in candidates if c["suppressed"]],
        "policy": profile.cancel_policy,
    }
