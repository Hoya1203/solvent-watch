"""Generate the example statements the demo replays.

This is **synthetic data**: a persona-shaped bank export for 이주호 (the student in
profile.json), not a real account. It is generated from a fixed seed so every run
of the repo sees identical numbers, and this generator is checked in so a judge
can see exactly how the story was built — and change it.

The story, one statement a month
--------------------------------
* 2026-11-30  a normal autumn: two paydays a month, four recurring bills, small
  daily spending. This is the first statement the agent ever sees (baseline).
* 2026-12-31  two money facts change at once — a new subscription (유튜브 프리미엄)
  and a 넷플릭스 price rise. The alert run.
* 2027-01-31  the bank re-issues the same month with only descriptions corrected.
  Same numbers, so the agent says nothing (silence), and a byte-identical re-send
  of that file is ignored as a duplicate.
* 2027-02-28  vacation hours cut the pay, 쿠팡와우 raises its price, and the danger
  date moves earlier — the run where a cancellation is proposed and refused.
* 2027-03-31  another new subscription appears; the refused proposal must not come
  back.

After the approved 납부일 변경 request, SKT lands on the 22nd from February.

Run: ``python scripts/make_example_data.py``
"""

from __future__ import annotations

import csv
import datetime as dt
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVENTS = ROOT / "events"

START = dt.date(2026, 9, 1)
OPENING_BALANCE = 264_000
SEED = 20261212

SALARY = [
    ("2026-09-06", 205_000),
    ("2026-09-21", 198_000),
    ("2026-10-06", 226_000),
    ("2026-10-21", 191_000),
    ("2026-11-06", 214_000),
    ("2026-11-21", 202_000),
    ("2026-12-06", 231_000),
    ("2026-12-21", 196_000),
    ("2027-01-06", 208_000),
    ("2027-01-21", 187_000),
    ("2027-02-06", 178_000),   # vacation: the shifts dry up
    ("2027-02-21", 163_000),
    ("2027-03-06", 219_000),
    ("2027-03-21", 204_000),
]

ALLOWANCE = [
    ("2026-09-25", 100_000),
    ("2026-10-27", 100_000),
    ("2026-11-26", 100_000),
    ("2026-12-27", 100_000),
    ("2027-01-26", 100_000),
    ("2027-02-26", 100_000),
    ("2027-03-26", 132_000),
]

BILLS = [
    ("2026-09-05", "부산화명 헬스클럽 자동결제", 39_000),
    ("2026-10-05", "부산화명 헬스클럽 자동결제", 39_000),
    ("2026-11-05", "부산화명 헬스클럽 자동결제", 39_000),
    ("2026-12-05", "부산화명 헬스클럽 자동결제", 39_000),
    ("2027-01-05", "부산화명 헬스클럽 자동결제", 39_000),
    ("2027-02-05", "부산화명 헬스클럽 자동결제", 39_000),
    ("2027-03-05", "부산화명 헬스클럽 자동결제", 39_000),
    ("2026-09-08", "넷플릭스", 13_500),
    ("2026-10-08", "넷플릭스", 13_500),
    ("2026-11-08", "넷플릭스", 13_500),
    ("2026-12-08", "넷플릭스", 17_000),          # price rise
    ("2027-01-08", "넷플릭스", 17_000),
    ("2027-02-08", "넷플릭스", 17_000),
    ("2027-03-08", "넷플릭스", 17_000),
    ("2026-09-15", "SKT 통신요금 자동이체", 33_000),
    ("2026-10-15", "SKT 통신요금 자동이체", 33_000),
    ("2026-11-15", "SKT 통신요금 자동이체", 33_000),
    ("2026-12-15", "SKT 통신요금 자동이체", 33_000),
    ("2027-01-15", "SKT 통신요금 자동이체", 33_000),
    ("2027-02-22", "SKT 통신요금 자동이체", 33_000),   # the approved request: 15th -> 22nd
    ("2027-03-22", "SKT 통신요금 자동이체", 33_000),
    ("2026-09-20", "쿠팡와우 멤버십", 7_890),
    ("2026-10-20", "쿠팡와우 멤버십", 7_890),
    ("2026-11-20", "쿠팡와우 멤버십", 7_890),
    ("2026-12-20", "쿠팡와우 멤버십", 7_890),
    ("2027-01-20", "쿠팡와우 멤버십", 7_890),
    ("2027-02-20", "쿠팡와우 멤버십", 9_900),          # price rise
    ("2027-03-20", "쿠팡와우 멤버십", 9_900),
    ("2026-12-03", "유튜브 프리미엄", 14_900),        # new subscription
    ("2027-01-03", "유튜브 프리미엄", 14_900),
    ("2027-02-03", "유튜브 프리미엄", 14_900),
    ("2027-03-03", "유튜브 프리미엄", 14_900),
    ("2027-03-27", "스포티파이 프리미엄", 10_900),    # new subscription, last run
]

# One-off spending that makes December the thin month: end-of-term books, a
# dentist visit, a winter jacket. Not recurring, but they move the balance.
ONE_OFFS = [
    ("2026-12-05", "동아대 교재 구입", 45_000),
    ("2026-12-10", "부산화명 치과의원", 35_000),
    # The row the bank later re-issues with a fuller description. Same money.
    ("2027-01-14", "GS25", 7_800),
]

# Daily discretionary spending: (from, to, base amount)
SPEND_PERIODS = [
    ("2026-09-01", "2027-01-31", 10_800),
    ("2027-02-01", "2027-03-31", 10_200),   # a little looser in the new term
]

MERCHANTS = [
    ("GS25 부산화명점", 0.22),
    ("CU 화명중앙점", 0.16),
    ("김밥천국 화명점", 0.14),
    ("이디야커피 화명점", 0.10),
    ("부산교통공사", 0.12),
    ("배달의민족", 0.09),
    ("쿠팡이츠", 0.05),
    ("다이소 화명점", 0.05),
    ("올리브영 화명점", 0.04),
    ("무신사", 0.03),
]

# One correction: the bank re-issues January with a description fixed. The amount
# and date are identical, so this must not look like news.
CORRECTIONS = {"2027-01-14": ("GS25", "GS25 부산화명점")}


def _spend_base(day: dt.date) -> float:
    for start, end, base in SPEND_PERIODS:
        if dt.date.fromisoformat(start) <= day <= dt.date.fromisoformat(end):
            return base
    return 10_800


def _merchant(rnd: random.Random) -> str:
    roll = rnd.random()
    cumulative = 0.0
    for name, weight in MERCHANTS:
        cumulative += weight
        if roll <= cumulative:
            return name
    return MERCHANTS[-1][0]


def build_rows(end: dt.date, *, corrected: bool = False) -> list[tuple[str, str, int, int]]:
    """Rows (date, desc, amount, balance) from START through ``end`` inclusive."""
    rnd = random.Random(SEED)
    events: dict[dt.date, list[tuple[str, int]]] = {}

    def add(date_text: str, desc: str, amount: int) -> None:
        day = dt.date.fromisoformat(date_text)
        if day > end:
            return
        events.setdefault(day, []).append((desc, amount))

    for date_text, amount in SALARY:
        add(date_text, "손정보쌈 부산화명점 급여", amount)
    for date_text, amount in ALLOWANCE:
        add(date_text, "이체입금 부모님 용돈", amount)
    for date_text, desc, amount in BILLS:
        add(date_text, desc, -amount)
    for date_text, desc, amount in ONE_OFFS:
        if corrected and desc == "GS25":
            desc = "GS25 부산화명점"
        add(date_text, desc, -amount)

    day = START
    while day <= end:
        base = _spend_base(day)
        if rnd.random() > 0.26:  # one day in four goes by without spending
            amount = int(round(base * rnd.uniform(0.35, 2.6) / 100.0)) * 100
            if amount > 0:
                desc = _merchant(rnd)
                if corrected and day.isoformat() in CORRECTIONS:
                    desc = CORRECTIONS[day.isoformat()][0]
                add(day.isoformat(), desc, -amount)
        day += dt.timedelta(days=1)

    balance = OPENING_BALANCE
    rows: list[tuple[str, str, int, int]] = []
    for day in sorted(events):
        for desc, amount in sorted(events[day], key=lambda item: item[0]):
            balance += amount
            rows.append((day.isoformat(), desc, amount, balance))
    return rows


def write_csv(path: Path, rows: list[tuple[str, str, int, int]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["거래일시", "적요", "출금액", "입금액", "잔액"])
        for date_text, desc, amount, balance in rows:
            out = f"{abs(amount):,}" if amount < 0 else ""
            inc = f"{amount:,}" if amount > 0 else ""
            writer.writerow([date_text, desc, out, inc, f"{balance:,}"])


CUTOFFS = [
    ("2026-11-30", "statement_2026-11-30.csv", False),
    ("2026-12-31", "statement_2026-12-31.csv", False),
    ("2027-01-31", "statement_2027-01-31.csv", False),
    ("2027-01-31", "statement_2027-01-31_reissue.csv", True),
    ("2027-02-28", "statement_2027-02-28.csv", False),
    ("2027-03-31", "statement_2027-03-31.csv", False),
]


def main() -> None:
    balances = []
    for cutoff, name, corrected in CUTOFFS:
        rows = build_rows(dt.date.fromisoformat(cutoff), corrected=corrected)
        write_csv(EVENTS / name, rows)
        negative = [row for row in rows if row[3] < 0]
        print(
            f"{name}: {len(rows)} rows, closing {rows[-1][3]:,}원, "
            f"min balance {min(row[3] for row in rows):,}원"
            + (f"  ⚠ negative days: {len(negative)}" if negative else "")
        )
        balances.append(rows[-1][3])
    # The same file under a different name: identical content, so it is a duplicate
    # event rather than news.
    duplicate = EVENTS / "statement_2027-01-31_reissue_resend.csv"
    duplicate.write_text(
        (EVENTS / "statement_2027-01-31_reissue.csv").read_text(encoding="utf-8"), encoding="utf-8"
    )
    print(f"{duplicate.name}: byte-identical to statement_2027-01-31_reissue.csv")


if __name__ == "__main__":
    main()
