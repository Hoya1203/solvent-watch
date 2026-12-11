"""The statement reader must be forgiving about format and honest about loss."""

from __future__ import annotations

from solvent_watch.statement import parse_text


def test_reads_korean_debit_credit_layout():
    text = (
        "거래일시,적요,출금액,입금액,잔액\n"
        '2026-11-01,GS25 부산화명점,"4,500",,"95,500"\n'
        '2026-11-06,손정보쌈 부산화명점 급여,,"205,000","300,500"\n'
    )
    statement = parse_text(text)
    assert len(statement.rows) == 2
    assert statement.rows[0].amount == -4500
    assert statement.rows[1].amount == 205000
    assert statement.closing_balance == 300500
    assert statement.opening_balance == 95500 + 4500


def test_reads_card_signed_amount_layout():
    text = "date,description,amount\n2026-11-02,CU 화명중앙점,-3200\n2026-11-03,환불,3200\n"
    statement = parse_text(text)
    assert [row.amount for row in statement.rows] == [-3200, 3200]


def test_counts_unreadable_rows_instead_of_dropping_them():
    text = "거래일시,적요,출금액,입금액\n2026-11-01,정상,-1000,\n무엇인가,깨진 줄,,\n2026-11-02,정상2,-2000,\n"
    statement = parse_text(text)
    assert len(statement.rows) == 2
    assert len(statement.skipped) == 1


def test_fingerprint_is_content_based_not_file_based():
    a = parse_text("거래일시,적요,출금액,입금액\n2026-11-01,GS25,-1000,\n", path="a.csv")
    b = parse_text("거래일시,적요,출금액,입금액\n2026-11-01,GS25,-1000,\n", path="b.csv")
    c = parse_text("거래일시,적요,출금액,입금액\n2026-11-01,GS25,-1001,\n", path="a.csv")
    assert a.fingerprint == b.fingerprint
    assert a.fingerprint != c.fingerprint


def test_handles_bom_and_dotted_dates():
    text = "\ufeff날짜,내용,금액\n2026.11.01,이디야,-2500\n"
    statement = parse_text(text)
    assert statement.rows[0].date == "2026-11-01"


def test_sorts_rows_by_date():
    text = "날짜,내용,금액\n2026-11-05,b,-100\n2026-11-01,a,-100\n"
    statement = parse_text(text)
    assert [row.date for row in statement.rows] == ["2026-11-01", "2026-11-05"]
    assert statement.period == ("2026-11-01", "2026-11-05")


def test_example_statement_has_no_unreadable_rows(statement_dec):
    assert statement_dec.rows
    assert statement_dec.skipped == []
    assert statement_dec.period == ("2026-09-01", "2026-12-31")
