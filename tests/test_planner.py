"""Planner: personalization, the weekly floor, and refusals that stick."""

from __future__ import annotations

from solvent_watch.forecast import forecast
from solvent_watch.ledger import analyse
from solvent_watch.planner import propose
from solvent_watch.profile import DEFAULTS, Profile, _merge


def _profile(**overrides):
    return Profile(data=_merge(DEFAULTS, overrides), source="<test>")


def _ledger_and_forecast(statement, as_of, profile):
    ledger = analyse(statement, today=as_of)
    return ledger, forecast(ledger, profile.data)


def test_preference_order_decides_the_first_action(statement_dec):
    ledger, fc = _ledger_and_forecast(statement_dec, "2026-12-31", _profile(monthly_savings_target_krw=150000))
    result = propose(ledger, _profile(monthly_savings_target_krw=150000), fc)
    assert result["chosen"], "a 31-day-earlier danger date must produce an action"
    assert result["chosen"][0]["kind"] == "bill_date_shift"


def test_cancel_first_profile_asks_for_the_cancellation_immediately(statement_dec):
    ledger, fc = _ledger_and_forecast(statement_dec, "2026-12-31", _profile())
    profile = _profile(preferences={"subscription_cancel": "allowed", "ranked_actions": ["cancel", "bill_date_shift"]})
    result = propose(ledger, profile, fc)
    assert result["chosen"][0]["kind"] == "cancel"
    assert "정기결제를 해지" in result["chosen"][0]["description"]


def test_last_resort_profile_does_not_lead_with_a_cancellation(statement_dec):
    profile = _profile()
    ledger, fc = _ledger_and_forecast(statement_dec, "2026-12-31", profile)
    result = propose(ledger, profile, fc)
    assert all(action["kind"] != "cancel" for action in result["chosen"])


def test_weekly_floor_removes_caps_that_would_go_below_it(statement_dec):
    harsh = _profile(preferences={"weekly_cap_floor_krw": 500000, "ranked_actions": ["spending_cap"]})
    ledger, fc = _ledger_and_forecast(statement_dec, "2026-12-31", harsh)
    result = propose(ledger, harsh, fc)
    assert all(candidate["kind"] != "spending_cap" for candidate in result["candidates"])


def test_imminent_danger_earns_one_cancellation_question(statement_feb):
    profile = _profile()
    ledger, fc = _ledger_and_forecast(statement_feb, "2027-02-28", profile)
    assert fc["p10_zero_in_days"] <= 14 or fc["prob_touch_zero"] >= 0.75
    result = propose(ledger, profile, fc)
    assert result["chosen"][0]["kind"] == "cancel"
    assert "여쭙습니다" in result["chosen"][0]["ask_reason"]


def test_a_refused_cancellation_is_not_offered_again(statement_feb):
    profile = _profile()
    ledger, fc = _ledger_and_forecast(statement_feb, "2027-02-28", profile)
    first = propose(ledger, profile, fc)
    refused = {c["signature"] for c in first["candidates"] if c["kind"] == "cancel"}
    assert refused
    result = propose(ledger, profile, fc, rejected=refused)
    assert all(action["kind"] != "cancel" for action in result["chosen"])
    assert result["suppressed"]


def test_cancel_cooldown_blocks_every_cancellation(statement_feb):
    profile = _profile()
    ledger, fc = _ledger_and_forecast(statement_feb, "2027-02-28", profile)
    result = propose(ledger, profile, fc, cancel_blocked=True)
    assert all(action["kind"] != "cancel" for action in result["chosen"])


def test_every_candidate_carries_its_numbers(statement_dec):
    profile = _profile()
    ledger, fc = _ledger_and_forecast(statement_dec, "2026-12-31", profile)
    result = propose(ledger, profile, fc)
    for candidate in result["candidates"]:
        effect = candidate["effect"]
        assert effect["days_gained"] >= 1
        assert "zero_in_days_after" in effect
        assert candidate["cost_note"]


def test_plan_is_deterministic(statement_dec):
    profile = _profile()
    ledger, fc = _ledger_and_forecast(statement_dec, "2026-12-31", profile)
    first = propose(ledger, profile, fc)
    second = propose(ledger, profile, fc)
    assert [(c["kind"], c["signature"]) for c in first["chosen"]] == [
        (c["kind"], c["signature"]) for c in second["chosen"]
    ]
