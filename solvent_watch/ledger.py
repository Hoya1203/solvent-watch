"""Ledger analysis: what repeats, what pays, and how the person actually spends.

Ported from Solvent v1 (`docs/engine/ledger.js`, MIT). The algorithms are kept
deliberately simple enough to be shown on screen, because a wrong "recurring"
claim produces a wrong forecast, and the person has to be able to see why the
agent believes it. Every recurring series carries its own evidence (the gaps
between charges and the amounts) into the trace.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

from .classify import display_name, merchant_key
from .statement import Statement, Transaction
from .util import (
    add_days,
    add_months,
    clamp,
    from_day,
    mad,
    mean,
    median,
    to_day,
    weekday as weekday_of,
)

CADENCES = [
    {"name": "weekly", "days": 7.0, "tol": 1.4},
    {"name": "biweekly", "days": 14.0, "tol": 2.2},
    {"name": "monthly", "days": 30.44, "tol": 4.0},
    {"name": "quarterly", "days": 91.3, "tol": 9.0},
    {"name": "yearly", "days": 365.25, "tol": 20.0},
]

# A category decides whether a repeating charge is a commitment or a habit.
COMMITTED_CATEGORIES = {
    "housing", "utilities", "subscription", "health", "education", "transfer", "debt", "income",
}

JOB_KEYWORDS = [
    ("storage", ("dropbox", "icloud", "google one", "onedrive", "box", "mega", "네이버 클라우드")),
    ("notes", ("notion", "evernote", "craft", "obsidian", "노션")),
    ("streaming", ("netflix", "넷플릭스", "hulu", "disney", "디즈니", "prime video", "애플tv", "웨이브", "티빙")),
    ("music", ("spotify", "스포티파이", "apple music", "멜론", "지니", "youtube premium", "유튜브프리미엄", "유튜브 프리미엄")),
    ("fitness", ("gym", "fitness", "헬스", "필라테스", "클래스패스")),
    ("cloud ai", ("openai", "chatgpt", "챗지피티", "claude", "클로드", "perplexity")),
]


def job_of(name: str) -> str | None:
    lowered = str(name).lower()
    for job, words in JOB_KEYWORDS:
        if any(word.lower() in lowered for word in words):
            return job
    return None


def match_cadence(intervals: Sequence[float]) -> dict | None:
    """Score how well a series of day-gaps matches a rhythm."""
    if len(intervals) < 2:
        return None
    med = median(intervals)
    best = None
    for cadence in CADENCES:
        if abs(med - cadence["days"]) > cadence["tol"]:
            continue
        within = sum(1 for gap in intervals if abs(gap - cadence["days"]) <= cadence["tol"] + 1)
        regularity = within / len(intervals)
        if best is None or regularity > best["regularity"]:
            best = {"cadence": cadence["name"], "regularity": regularity, "median_interval": med}
    if best is None or best["regularity"] < 0.55:
        return None
    return best


def advance_by(iso: str, cadence: str) -> str:
    if cadence == "weekly":
        return add_days(iso, 7)
    if cadence == "biweekly":
        return add_days(iso, 14)
    if cadence == "monthly":
        return add_months(iso, 1)
    if cadence == "quarterly":
        return add_months(iso, 3)
    if cadence == "yearly":
        return add_months(iso, 12)
    return add_days(iso, 30)


def next_due_after(last_date: str, cadence: str, today: str) -> str:
    iso = advance_by(last_date, cadence)
    guard = 0
    while to_day(iso) < to_day(today) and guard < 60:
        iso = advance_by(iso, cadence)
        guard += 1
    return iso


def next_occurrences(series: dict, start_iso: str, horizon_days: int) -> list[int]:
    """Every occurrence of a series inside [start, start+horizon) as day numbers."""
    start = to_day(start_iso)
    out: list[int] = []
    iso = series["next_due_date"]
    guard = 0
    while to_day(iso) < start and guard < 60:
        iso = advance_by(iso, series["cadence"])
        guard += 1
    guard = 0
    while to_day(iso) < start + horizon_days and guard < 200:
        out.append(to_day(iso))
        iso = advance_by(iso, series["cadence"])
        guard += 1
    return out


@dataclass
class Ledger:
    today: str
    start_balance: int
    recurring: list[dict] = field(default_factory=list)
    suspected_new: list[dict] = field(default_factory=list)
    income: dict = field(default_factory=dict)
    spend: dict = field(default_factory=dict)
    transaction_count: int = 0
    skipped: int = 0
    period: tuple[str, str] = ("", "")
    fingerprint: str = ""

    def as_dict(self) -> dict:
        return {
            "today": self.today,
            "start_balance": self.start_balance,
            "period": {"start": self.period[0], "end": self.period[1]},
            "transactions": self.transaction_count,
            "skipped_rows": self.skipped,
            "fingerprint": self.fingerprint,
            "recurring": [
                {
                    "id": s["id"],
                    "name": s["name"],
                    "category": s["category"],
                    "sign": s["sign"],
                    "cadence": s["cadence"],
                    "amount": s["amount"],
                    "latest_amount": s["latest_amount"],
                    "next_due_date": s["next_due_date"],
                    "confidence": round(s["confidence"], 2),
                    "committed": s["committed"],
                    "flags": s["flags"],
                    "evidence": s["evidence"],
                }
                for s in self.recurring
            ],
            "suspected_new": self.suspected_new,
            "income": self.income,
            "spend": {
                "weekly_mean": round(self.spend.get("overall_daily", 0) * 7),
                "zero_day_share": round(self.spend.get("zero_share", 0), 2),
            },
        }


def detect_recurring(transactions: list[Transaction], today: str) -> list[dict]:
    groups: dict[str, list[Transaction]] = {}
    for tx in transactions:
        sign = "+" if tx.amount > 0 else "-"
        groups.setdefault(f"{tx.key}{sign}", []).append(tx)

    series: list[dict] = []
    for group_id, rows in groups.items():
        if len(rows) < 3:
            continue
        rows = sorted(rows, key=lambda t: (t.date, t.row))
        intervals = [
            to_day(rows[i].date) - to_day(rows[i - 1].date) for i in range(1, len(rows))
        ]
        match = match_cadence(intervals)
        if match is None:
            continue

        amounts = [abs(r.amount) for r in rows]
        med_amount = median(amounts)
        spread = 0.0 if med_amount == 0 else mad(amounts) / med_amount
        last = rows[-1]
        # A habit that happens to repeat monthly is not a bill: groceries, a
        # pharmacy run, a 다이소 trip. Only commitment-shaped lines become series.
        if last.category not in COMMITTED_CATEGORIES:
            continue
        prior = amounts[:-1]
        previous_amount = amounts[-2] if len(amounts) >= 2 else med_amount

        price_hike = (
            last.amount < 0
            and last.category in {"subscription", "utilities"}
            and len(amounts) >= 3
            and amounts[-1] > previous_amount * 1.045
        )
        trial = len(amounts) >= 2 and amounts[0] <= med_amount * 0.25 and med_amount > 3
        varies = spread > 0.08

        count_factor = min(1.0, len(rows) / 6)
        amount_stability = 1 - min(1.0, spread / 0.15)
        confidence = clamp(0.5 * match["regularity"] + 0.3 * count_factor + 0.2 * amount_stability, 0, 0.99)

        series.append(
            {
                "id": group_id,
                "key": last.key,
                "name": display_name(last.desc),
                "category": last.category,
                "sign": "in" if last.amount > 0 else "out",
                "cadence": match["cadence"],
                "interval_days": match["median_interval"],
                "amounts": amounts,
                "previous_amount": previous_amount,
                "amount": med_amount,
                "latest_amount": amounts[-1],
                "latest_date": last.date,
                "day_of_month": int(last.date[8:10]),
                "first_date": rows[0].date,
                "last_date": last.date,
                "next_due_date": next_due_after(last.date, match["cadence"], today),
                "occurrences": len(rows),
                "confidence": confidence,
                "committed": last.category in COMMITTED_CATEGORIES,
                "flags": {
                    "price_hike": price_hike,
                    "price_hike_amount": (amounts[-1] - previous_amount) if price_hike else 0,
                    "trial": trial,
                    "varies": varies,
                    "duplicate_of": None,
                    "job": None,
                },
                "evidence": {
                    "intervals": intervals,
                    "regularity": round(match["regularity"], 2),
                    "spread": round(spread, 3),
                },
                "transaction_ids": [r.id for r in rows],
            }
        )

    # Two bills doing the same job is money the person can usually get back.
    active_subscriptions = [s for s in series if s["sign"] == "out" and s["committed"]]
    for candidate in active_subscriptions:
        job = job_of(candidate["name"])
        if job is None:
            continue
        twin = next(
            (
                other
                for other in active_subscriptions
                if other is not candidate and job_of(other["name"]) == job and other["cadence"] == candidate["cadence"]
            ),
            None,
        )
        if twin is None:
            continue
        cheaper = candidate if candidate["amount"] <= twin["amount"] else twin
        pricier = twin if cheaper is candidate else candidate
        if pricier["flags"]["duplicate_of"] is None and cheaper["flags"]["duplicate_of"] is None:
            pricier["flags"]["duplicate_of"] = cheaper["name"]
            pricier["flags"]["job"] = job

    series.sort(key=lambda s: s["amount"], reverse=True)
    return series


def suspected_new_charges(transactions: list[Transaction], recurring: list[dict]) -> list[dict]:
    """Committing charges that are not yet a rhythm.

    A subscription needs three occurrences before its cadence is believable, but
    the *first* charge is already money leaving every month. Those are surfaced
    as candidates with their own evidence ("1회 관측"), never as confirmed bills.
    """
    known_ids = {tid for series in recurring for tid in series["transaction_ids"]}
    known_keys = {series["key"] for series in recurring if series["sign"] == "out"}
    out: list[dict] = []
    for tx in transactions:
        if tx.amount >= 0 or tx.category not in {"subscription", "utilities", "health", "education"}:
            continue
        if tx.id in known_ids or tx.key in known_keys:
            continue
        if tx.category not in {"subscription", "utilities"}:
            continue
        out.append(
            {
                "key": tx.key,
                "name": display_name(tx.desc),
                "amount": abs(tx.amount),
                "date": tx.date,
                "category": tx.category,
                "occurrences": 1,
                "evidence": "이번 명세서에서 처음 관측된 정기결제 후보 (1회)",
            }
        )
    return out


def model_income(transactions: list[Transaction], recurring: list[dict], span_days: int) -> dict:
    credits = [t for t in transactions if t.amount > 0]
    scheduled_ids = {tid for s in recurring if s["sign"] == "in" for tid in s["transaction_ids"]}
    streams = []
    for series in recurring:
        if series["sign"] != "in":
            continue
        amounts = series["amounts"]
        spread = (max(amounts) - min(amounts)) / median(amounts) if len(amounts) > 1 and median(amounts) else 0.0
        streams.append(
            {
                "id": series["id"],
                "name": series["name"],
                "amount": series["amount"],
                "latest_amount": series["latest_amount"],
                "variability": clamp(spread, 0.0, 0.5),
                "next_due_date": series["next_due_date"],
                "interval_days": int(round(series["interval_days"])),
                "cadence": series["cadence"],
                "reliability": clamp(0.95 - spread * 0.4, 0.55, 0.97),
            }
        )

    background = [t for t in credits if t.id not in scheduled_ids]
    background_total = sum(t.amount for t in background)
    months = max(1.0, span_days / 30.44)
    monthly = sum(s["amount"] * 30.44 / s["interval_days"] for s in streams) + background_total / months
    return {
        "streams": streams,
        "background": {
            "daily_rate": background_total / max(1, span_days),
            "monthly_average": background_total / months,
            "count": len(background),
        },
        "monthly_average": monthly,
    }


def build_spend_profile(transactions: list[Transaction], recurring: list[dict], span_days: int) -> dict:
    """Per-weekday discretionary spending, bootstrapped from the person's own days."""
    excluded = {tid for series in recurring for tid in series["transaction_ids"]}
    daily: dict[int, float] = {}
    for tx in transactions:
        if tx.id in excluded or tx.amount >= 0 or tx.category in {"transfer", "income"}:
            continue
        if tx.category in {"housing", "utilities", "subscription", "debt", "education"}:
            continue
        daily[tx.day] = daily.get(tx.day, 0.0) + abs(tx.amount)

    by_weekday: list[list[float]] = [[] for _ in range(7)]
    for day, value in daily.items():
        by_weekday[weekday_of(day)].append(value)

    values = list(daily.values())
    overall = mean(values) if values else 0.0
    days = max(7, int(round(span_days)))
    zero_share = clamp((days - len(daily)) / days, 0, 0.85)
    weekday_mean = [mean(v) if v else overall for v in by_weekday]
    weekday_zero = [
        clamp(1 - len(v) / max(1, round(days / 7)), 0, 0.85) for v in by_weekday
    ]
    multipliers = sorted(values)[: min(24, len(values))] if values else [1.0]
    scale = mean(multipliers) or 1.0
    multipliers = [clamp(v / scale, 0.15, 3.0) for v in multipliers]

    return {
        "weekday_mean": weekday_mean,
        "weekday_zero": weekday_zero,
        "multipliers": multipliers,
        "overall_daily": overall if values else 1.0,
        "zero_share": zero_share,
        "observed_days": len(daily),
    }


def analyse(statement: Statement, today: str | None = None) -> Ledger:
    """Turn a parsed statement into the ledger the forecast runs on."""
    if not statement.rows:
        raise ValueError("명세서에 읽을 수 있는 거래가 없습니다")
    last_date = statement.rows[-1].date
    today = today or last_date
    span_days = max(1, to_day(last_date) - to_day(statement.rows[0].date) + 1)
    recurring = detect_recurring(statement.rows, today)
    income = model_income(statement.rows, recurring, span_days)
    spend = build_spend_profile(statement.rows, recurring, span_days)

    # The forecast starts from the balance the person has *now* (the closing
    # balance of this statement), not from the start of the exported history.
    start_balance = statement.closing_balance
    if start_balance is None:
        start_balance = 0
        for tx in statement.rows:
            if tx.date <= today:
                start_balance += tx.amount
    return Ledger(
        today=today,
        start_balance=int(start_balance),
        recurring=recurring,
        suspected_new=suspected_new_charges(statement.rows, recurring),
        income=income,
        spend=spend,
        transaction_count=len(statement.rows),
        skipped=len(statement.skipped),
        period=statement.period,
        fingerprint=statement.fingerprint,
    )
