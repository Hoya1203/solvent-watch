"""Ledger: what repeats, what raised its price, what is only a habit."""

from __future__ import annotations

from solvent_watch.ledger import analyse, match_cadence


def _by_name(ledger, name):
    return next(series for series in ledger.recurring if series["name"] == name)


def test_monthly_bills_are_detected_with_evidence(statement_dec):
    ledger = analyse(statement_dec, today="2026-12-31")
    skt = _by_name(ledger, "SKT 통신요금 자동이체")
    assert skt["cadence"] == "monthly"
    assert skt["amount"] == 33000
    assert skt["evidence"]["intervals"] == [30, 31, 30]
    assert skt["evidence"]["regularity"] >= 0.55
    assert skt["committed"] is True


def test_irregular_salary_is_still_a_stream(statement_dec):
    ledger = analyse(statement_dec, today="2026-12-31")
    pay = _by_name(ledger, "손정보쌈 부산화명점 급여")
    assert pay["sign"] == "in"
    assert pay["cadence"] == "biweekly"
    assert pay["occurrences"] >= 3
    # Amounts differ month to month, and the income model keeps that variance.
    stream = next(s for s in analyse(statement_dec, today="2026-12-31").income["streams"] if s["name"].startswith("손정보쌈"))
    assert 0 < stream["variability"] < 0.5


def test_price_rise_is_flagged_against_the_previous_charge(statement_dec):
    ledger = analyse(statement_dec, today="2026-12-31")
    netflix = _by_name(ledger, "넷플릭스")
    assert netflix["flags"]["price_hike"] is True
    assert netflix["flags"]["price_hike_amount"] == 3500
    assert netflix["previous_amount"] == 13500
    assert netflix["latest_amount"] == 17000


def test_a_habit_that_repeats_is_not_a_bill():
    text = (
        "거래일시,적요,출금액,입금액\n"
        "2026-09-14,다이소 화명점,-12000,\n"
        "2026-10-14,다이소 화명점,-12000,\n"
        "2026-11-14,다이소 화명점,-12000,\n"
    )
    from solvent_watch.statement import parse_text

    ledger = analyse(parse_text(text), today="2026-11-30")
    assert ledger.recurring == []


def test_a_first_subscription_charge_is_suspected_not_confirmed(statement_dec):
    ledger = analyse(statement_dec, today="2026-12-31")
    names = [item["name"] for item in ledger.suspected_new]
    assert "유튜브 프리미엄" in names
    item = next(i for i in ledger.suspected_new if i["name"] == "유튜브 프리미엄")
    assert item["occurrences"] == 1
    assert "1회" in item["evidence"]


def test_forecast_starts_from_the_balance_now(statement_dec):
    ledger = analyse(statement_dec, today="2026-12-31")
    assert ledger.start_balance == statement_dec.closing_balance


def test_cadence_matcher_rejects_noise():
    assert match_cadence([30, 31, 30])["cadence"] == "monthly"
    assert match_cadence([3, 40, 12]) is None
    assert match_cadence([7, 7, 8])["cadence"] == "weekly"
