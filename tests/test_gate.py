"""The diff gate: the rules that decide whether the agent is allowed to speak."""

from __future__ import annotations

from solvent_watch.gate import evaluate
from solvent_watch.profile import load_profile


def _report(
    *,
    report_id="rep-1",
    as_of="2027-01-31",
    fingerprint="fp-1",
    zero_date="2027-03-15",
    zero_in=43,
    prob=0.3,
    p50_end=300_000,
    saving=-40_000,
    suspected_new=(),
    price_hikes=(),
    recurring=(),
):
    return {
        "report_id": report_id,
        "as_of": as_of,
        "statement": {"fingerprint": fingerprint, "period": {"start": "2026-09-01", "end": as_of}, "rows": 100, "skipped": 0},
        "forecast": {
            "start": as_of,
            "start_balance": 300_000,
            "p10_zero_date": zero_date,
            "p10_zero_in_days": zero_in,
            "prob_touch_zero": prob,
            "p50_end": p50_end,
            "monthly_saving_p50": saving,
            "safe_to_spend_7d": 100_000,
        },
        "recurring": list(recurring),
        "suspected_new": list(suspected_new),
        "price_hikes": list(price_hikes),
        "income_streams": [],
    }


def _profile():
    return load_profile()


def test_first_statement_is_a_quiet_baseline():
    verdict = evaluate(None, _report(), _profile())
    assert verdict["decision"] == "baseline"
    assert verdict["lines"] == []
    assert verdict["ignored"][0]["code"] == "baseline"


def test_first_statement_speaks_when_it_is_already_urgent():
    verdict = evaluate(None, _report(zero_in=10, prob=0.8), _profile())
    assert verdict["decision"] == "alert"
    assert verdict["reasons"][0]["code"] == "baseline_risk"


def test_identical_statement_is_a_duplicate_and_costs_nothing():
    verdict = evaluate(
        _report(), _report(report_id="rep-2"), _profile(), processed_fingerprints={"fp-1"}
    )
    assert verdict["decision"] == "duplicate"
    assert verdict["lines"] == []
    assert verdict["ignored"][0]["code"] == "duplicate_statement"


def test_danger_closer_by_the_threshold_alerts():
    prev = _report(zero_in=43)
    new = _report(report_id="rep-2", zero_date="2027-02-15", zero_in=15)
    verdict = evaluate(prev, new, _profile())
    assert verdict["decision"] == "alert"
    assert verdict["reasons"][0]["code"] == "zero_date_shift"
    assert verdict["reasons"][0]["detail"]["days"] == 28


def test_below_the_threshold_stays_silent():
    prev = _report(zero_in=43)
    new = _report(report_id="rep-2", zero_date="2027-03-13", zero_in=41)
    verdict = evaluate(prev, new, _profile())
    assert verdict["decision"] == "silence"
    assert verdict["lines"] == []


def test_same_numbers_one_more_day_is_silence():
    prev = _report(zero_in=43)
    new = _report(report_id="rep-2", zero_in=43)
    assert evaluate(prev, new, _profile())["decision"] == "silence"


def test_new_recurring_charge_alerts_once():
    new = _report(
        report_id="rep-2",
        suspected_new=[{"key": "유튜브 프리미엄", "name": "유튜브 프리미엄", "amount": 14900, "date": "2026-12-03", "evidence": "1회"}],
    )
    first = evaluate(_report(), new, _profile())
    assert first["decision"] == "alert"
    assert first["reasons"][0]["code"] == "new_recurring"
    # The second statement that still shows the same charge is not news.
    again = evaluate(new, _report(report_id="rep-3", suspected_new=new["suspected_new"]), _profile())
    assert again["decision"] == "silence"


def test_price_rise_needs_both_amount_and_percentage():
    big = _report(
        report_id="rep-2",
        price_hikes=[{"key": "넷플릭스", "name": "넷플릭스", "prev_amount": 13500, "amount": 17000, "delta": 3500, "pct": 0.259}],
    )
    assert evaluate(_report(), big, _profile())["decision"] == "alert"
    tiny = _report(
        report_id="rep-2",
        price_hikes=[{"key": "넷플릭스", "name": "넷플릭스", "prev_amount": 13500, "amount": 13550, "delta": 50, "pct": 0.004}],
    )
    assert evaluate(_report(), tiny, _profile())["decision"] == "silence"


def test_savings_target_is_a_profile_rule():
    prev = _report(saving=200_000)
    new = _report(report_id="rep-2", saving=-80_000)
    verdict = evaluate(prev, new, _profile())
    assert verdict["decision"] == "alert"
    assert any(reason["code"] == "savings_goal" for reason in verdict["reasons"])

    # The same statement under a profile with no savings goal says nothing.
    lenient = load_profile_object({"monthly_savings_target_krw": 0, "silence": {"alert_on_savings_goal": False}})
    assert evaluate(prev, new, lenient)["decision"] == "silence"


def test_resolved_news_is_one_line():
    prev = _report(zero_in=15, zero_date="2027-02-15")
    new = _report(report_id="rep-2", zero_in=43, zero_date="2027-03-15")
    verdict = evaluate(prev, new, _profile())
    assert verdict["decision"] == "resolved"
    assert len(verdict["lines"]) == 1


def test_rejected_proposals_are_reported_as_suppressed():
    verdict = evaluate(
        _report(),
        _report(report_id="rep-2", zero_in=10, prob=0.9),
        _profile(),
        rejected_signatures={"cancel:부산화명 헬스클럽 자동결제"},
    )
    assert verdict["suppressed"]
    assert "다시 올리지 않았습니다" in verdict["suppressed"][0]["text"]


def load_profile_object(data):
    from solvent_watch.profile import DEFAULTS, Profile, _merge

    return Profile(data=_merge(DEFAULTS, data), source="<test>")
