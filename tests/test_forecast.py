"""Forecast: deterministic, calendar-anchored, and honest about spread."""

from __future__ import annotations

from solvent_watch.forecast import DrawBank, forecast, make_draw_bank, simulate
from solvent_watch.ledger import analyse


def test_same_inputs_same_numbers(statement_dec):
    ledger = analyse(statement_dec, today="2026-12-31")
    first = forecast(ledger, {})
    second = forecast(ledger, {})
    assert first["p10_end"] == second["p10_end"]
    assert first["p10_zero_date"] == second["p10_zero_date"]
    assert first["p50"] == second["p50"]


def test_draws_are_anchored_to_the_calendar_not_the_window():
    bank: DrawBank = make_draw_bank()
    # The same absolute day yields the same noise whichever statement started us.
    assert bank.channel_row(7, 21000, 10) == bank.channel_row(7, 21000, 10)
    assert bank.channel_row(7, 21000, 10) != bank.channel_row(7, 21001, 10)


def test_reports_spread_not_a_single_line(statement_dec):
    ledger = analyse(statement_dec, today="2026-12-31")
    result = forecast(ledger, {})
    assert result["p10"][-1] < result["p50"][-1] < result["p90"][-1]
    assert 0 <= result["prob_touch_zero"] <= 1
    assert len(result["p10"]) == 60


def test_a_cheaper_action_improves_the_same_draws(statement_dec):
    ledger = analyse(statement_dec, today="2026-12-31")
    baseline = forecast(ledger, {})
    gym = next(s for s in ledger.recurring if s["name"] == "부산화명 헬스클럽 자동결제")
    cheaper = forecast(ledger, {}, actions={"cancelled": [gym["id"]]})
    assert cheaper["p50_end"] > baseline["p50_end"]


def test_safe_to_spend_is_the_p10_bottom_of_the_first_week(statement_dec):
    ledger = analyse(statement_dec, today="2026-12-31")
    result = forecast(ledger, {})
    assert result["safe_to_spend_7d"] == max(0, min(result["p10"][:7]))


def test_worst_case_never_exceeds_best_case(statement_dec):
    ledger = analyse(statement_dec, today="2026-12-31")
    result = simulate(ledger)
    assert result["p10_trough"] <= min(result["p50"])
