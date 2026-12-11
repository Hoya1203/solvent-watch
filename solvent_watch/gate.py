"""The diff gate — the part that decides whether the agent is allowed to speak.

This file is the opinion of the project: a personal agent earns trust by being
quiet. Every rule below is a *change* rule, evaluated against the last report
the user actually saw, and anything that is not a change produces zero lines.

Rules
-----
1. duplicate   the same statement content was already processed -> no work, no message
2. baseline    nothing was ever reported -> record quietly (unless already dangerous)
3. zero_date   the date the 10th-percentile balance touches 0 moves earlier by
               >= profile.silence.zero_date_shift_days -> alert
4. new_recurring  a committing charge appears for the first time -> alert
5. price_hike  a known recurring charge rises above the profile's thresholds -> alert
6. savings_goal  the median 60-day end balance falls below the profile's monthly
               savings target -> alert (this rule only exists because the profile does)
7. resolved    something previously reported is gone -> one line of good news
8. otherwise   0 lines

A proposal the user rejected is never raised again: the gate hands the planner
the rejected signatures and reports them as suppressed instead of re-asking.
"""

from __future__ import annotations

from .profile import Profile
from .util import krw, to_day


def _zero_shift(prev: dict | None, new: dict) -> dict | None:
    """How much closer the danger got, measured from each statement's own date.

    Comparing calendar dates would punish a statement simply for being exported a
    month later with the same risk. What matters to the person is *how many days
    away* the danger is, so that is what is compared.
    """
    prev_forecast = (prev or {}).get("forecast", {})
    new_forecast = new.get("forecast", {})
    new_days = new_forecast.get("p10_zero_in_days")
    if new_days is None:
        return None
    prev_days = prev_forecast.get("p10_zero_in_days")
    if prev_days is None:
        return {"from": None, "to": new_forecast.get("p10_zero_date"), "days": None}
    return {
        "from": prev_forecast.get("p10_zero_date"),
        "to": new_forecast.get("p10_zero_date"),
        "days": prev_days - new_days,
        "prev_in_days": prev_days,
        "new_in_days": new_days,
    }


def _hike_signature(hike: dict) -> str:
    return f"hike:{hike['key']}:{hike['amount']}"


def _new_signature(item: dict) -> str:
    return f"new:{item['key']}"


def evaluate(
    prev: dict | None,
    new: dict,
    profile: Profile,
    *,
    processed_fingerprints: set[str] | None = None,
    rejected_signatures: set[str] | None = None,
) -> dict:
    processed_fingerprints = processed_fingerprints or set()
    rejected_signatures = rejected_signatures or set()
    fingerprint = new["statement"]["fingerprint"]
    verdict: dict = {
        "decision": "silence",
        "lines": [],
        "reasons": [],
        "resolved": [],
        "suppressed": [],
        "ignored": [],
        "metrics": {
            "as_of": new["as_of"],
            "zero_date_prev": (prev or {}).get("forecast", {}).get("p10_zero_date"),
            "zero_date_new": new.get("forecast", {}).get("p10_zero_date"),
            "p50_end_prev": (prev or {}).get("forecast", {}).get("p50_end"),
            "p50_end_new": new.get("forecast", {}).get("p50_end"),
            "prob_touch_zero": new.get("forecast", {}).get("prob_touch_zero"),
            "baseline_report": (prev or {}).get("report_id"),
        },
    }

    # 1. duplicate ------------------------------------------------------------
    if fingerprint in processed_fingerprints:
        verdict["decision"] = "duplicate"
        verdict["ignored"].append(
            {
                "code": "duplicate_statement",
                "text": f"이미 처리한 명세서와 내용이 같습니다 (지문 {fingerprint}). 다시 계산하지 않습니다.",
            }
        )
        verdict["metrics"]["duplicate_of"] = sorted(processed_fingerprints)[0] if processed_fingerprints else None
        return verdict

    # 2. baseline -------------------------------------------------------------
    if prev is None:
        risk = new.get("forecast", {}).get("prob_touch_zero", 0) >= 0.5 and (
            new.get("forecast", {}).get("p10_zero_in_days") or 99
        ) <= 30
        if risk:
            verdict["decision"] = "alert"
            verdict["reasons"].append(
                {
                    "code": "baseline_risk",
                    "text": "첫 명세서인데 이미 60일 안에 잔고가 0에 닿을 확률이 "
                    f"{new['forecast']['prob_touch_zero'] * 100:.0f}%입니다.",
                }
            )
        else:
            verdict["decision"] = "baseline"
            verdict["ignored"].append(
                {"code": "baseline", "text": "첫 명세서입니다. 비교할 이전 보고가 없어 기준선만 저장합니다."}
            )
        verdict["lines"] = [r["text"] for r in verdict["reasons"]]
        return verdict

    prev_forecast = prev.get("forecast", {})
    new_forecast = new.get("forecast", {})

    # 3. zero date moved earlier ---------------------------------------------
    shift = _zero_shift(prev, new)
    threshold = profile.zero_date_shift_days
    if shift and shift["from"] is None:
        verdict["reasons"].append(
            {
                "code": "zero_date_new",
                "text": f"60일 안에 잔고가 0원에 닿는 날이 새로 생겼습니다 ({shift['to']}).",
                "detail": shift,
            }
        )
    elif shift and shift["days"] is not None:
        if shift["days"] >= threshold:
            verdict["reasons"].append(
                {
                    "code": "zero_date_shift",
                    "text": f"잔고가 0원에 닿기까지 {shift['prev_in_days']}일 남았는데 이제 "
                    f"{shift['new_in_days']}일입니다 ({shift['days']}일 앞당겨짐, 기준 {threshold}일).",
                    "detail": shift,
                }
            )
        elif shift["days"] <= -threshold:
            verdict["resolved"].append(
                {
                    "code": "zero_date_later",
                    "text": f"잔고가 0원에 닿기까지 {shift['prev_in_days']}일 → {shift['new_in_days']}일로 "
                    f"{abs(shift['days'])}일 늘었습니다.",
                    "detail": shift,
                }
            )

    # 4. new committing charges ----------------------------------------------
    prev_new_keys = {item["key"] for item in prev.get("suspected_new", [])}
    prev_recurring_keys = {item["key"] for item in prev.get("recurring", []) if item.get("sign") == "out"}
    for item in new.get("suspected_new", []):
        if item["key"] in prev_new_keys or item["key"] in prev_recurring_keys:
            continue
        verdict["reasons"].append(
            {
                "code": "new_recurring",
                "text": f"새 정기결제로 보이는 청구가 처음 잡혔습니다: {item['name']} {krw(item['amount'])} "
                f"({item['date']}, {item['evidence']}).",
                "detail": item,
            }
        )
    new_keys_now = {item["key"] for item in new.get("suspected_new", [])}
    for item in prev.get("suspected_new", []):
        if item["key"] not in new_keys_now and item["key"] not in {
            r["key"] for r in new.get("recurring", [])
        }:
            verdict["resolved"].append(
                {
                    "code": "new_recurring_resolved",
                    "text": f"{item['name']} 청구가 이번 명세서에는 없습니다.",
                    "detail": item,
                }
            )

    # 5. price rises ----------------------------------------------------------
    prev_hikes = {_hike_signature(h) for h in prev.get("price_hikes", [])}
    min_amount = int(profile.silence.get("min_price_increase_krw", 1000))
    min_pct = float(profile.silence.get("min_price_increase_pct", 0.03))
    for hike in new.get("price_hikes", []):
        if _hike_signature(hike) in prev_hikes:
            continue
        if hike["delta"] < min_amount or hike["pct"] < min_pct:
            continue
        verdict["reasons"].append(
            {
                "code": "price_hike",
                "text": f"{hike['name']} 요금이 {krw(hike['prev_amount'])} → {krw(hike['amount'])}로 "
                f"{krw(hike['delta'])} 올랐습니다.",
                "detail": hike,
            }
        )

    # 6. savings target (only because the profile asks for it) ----------------
    target = profile.savings_target
    if profile.silence.get("alert_on_savings_goal", True) and target > 0:
        new_saving = new_forecast.get("monthly_saving_p50", 0)
        prev_saving = prev_forecast.get("monthly_saving_p50", 0)
        if new_saving < target and (prev_saving >= target or new_saving < prev_saving - 20000):
            pace = (
                f"한 달에 {krw(new_saving)}씩 모입니다"
                if new_saving >= 0
                else f"한 달에 {krw(-new_saving)}씩 줄어듭니다"
            )
            verdict["reasons"].append(
                {
                    "code": "savings_goal",
                    "text": f"지금 속도면 {pace}. 프로필의 월 저축 목표 "
                    f"{krw(target)}에 {krw(target - new_saving)} 모자랍니다.",
                    "detail": {"target": target, "monthly_saving_p50": new_saving},
                }
            )

    # 7. rejected proposals are never re-asked --------------------------------
    for signature in sorted(rejected_signatures):
        kind, _, target = signature.partition(":")
        label = {"cancel": "해지 제안", "bill_date_shift": "납부일 변경 제안", "plan_downgrade": "요금제 변경 제안"}.get(
            kind, "제안"
        )
        verdict["suppressed"].append(
            {
                "code": "rejected_before",
                "signature": signature,
                "text": f"지난번 거절하신 {label}({target})은 이번에도 다시 올리지 않았습니다.",
            }
        )

    if verdict["reasons"]:
        verdict["decision"] = "alert"
    elif verdict["resolved"]:
        verdict["decision"] = "resolved"
    else:
        verdict["decision"] = "silence"

    verdict["lines"] = [r["text"] for r in verdict["reasons"]] + [r["text"] for r in verdict["resolved"]]
    return verdict
