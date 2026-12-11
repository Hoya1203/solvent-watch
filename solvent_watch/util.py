"""Small deterministic helpers shared by the ledger, forecast and gate.

The random number generator is a fixed 32-bit xorshift so that a trace recorded
today reproduces byte for byte on a judge's machine. Nothing here depends on the
host clock: "today" is always passed in explicitly.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
from typing import Iterable, Sequence

DAY_ZERO = _dt.date(1970, 1, 1)


# --------------------------------------------------------------------------- #
# Dates. The whole project speaks ISO dates ("2026-12-05") and day numbers
# (days since 1970-01-01) because simulations add and compare days constantly.
# --------------------------------------------------------------------------- #
def to_day(iso: str) -> int:
    return (_dt.date.fromisoformat(iso) - DAY_ZERO).days


def from_day(day: int) -> str:
    return (DAY_ZERO + _dt.timedelta(days=day)).isoformat()


def add_days(iso: str, days: int) -> str:
    return from_day(to_day(iso) + days)


def add_months(iso: str, months: int) -> str:
    d = _dt.date.fromisoformat(iso)
    month_index = (d.year * 12 + d.month - 1) + months
    year, month = divmod(month_index, 12)
    month += 1
    # Keep the day-of-month stable; clamp at the end of a short month.
    day = d.day
    while day > 28:
        try:
            return _dt.date(year, month, day).isoformat()
        except ValueError:
            day -= 1
    return _dt.date(year, month, day).isoformat()


def weekday(iso_or_day: str | int) -> int:
    day = to_day(iso_or_day) if isinstance(iso_or_day, str) else iso_or_day
    return (_dt.date.fromisoformat(from_day(day))).weekday()


def month_of(iso: str) -> str:
    return iso[:7]


# --------------------------------------------------------------------------- #
# Statistics
# --------------------------------------------------------------------------- #
def mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def median(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return float(ordered[mid])
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def mad(values: Sequence[float]) -> float:
    """Median absolute deviation around the median."""
    if not values:
        return 0.0
    med = median(values)
    return median([abs(v - med) for v in values])


def quantile(values: Sequence[float], q: float) -> float:
    """Linear-interpolated quantile on the sorted sample (q in [0, 1])."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    pos = (len(ordered) - 1) * max(0.0, min(1.0, q))
    lo = int(pos)
    hi = min(lo + 1, len(ordered) - 1)
    frac = pos - lo
    return ordered[lo] * (1 - frac) + ordered[hi] * frac


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def rng(seed: int):
    """Deterministic uniform generator in [0, 1). xorshift32, no dependencies."""
    state = seed & 0xFFFFFFFF or 0x9E3779B9

    def _next() -> float:
        nonlocal state
        state ^= (state << 13) & 0xFFFFFFFF
        state ^= state >> 17
        state ^= (state << 5) & 0xFFFFFFFF
        state &= 0xFFFFFFFF
        return state / 4294967296.0

    return _next


# --------------------------------------------------------------------------- #
# Money formatting used in every user-facing sentence and card.
# --------------------------------------------------------------------------- #
def krw(amount: float | int) -> str:
    """Format Korean won the way a person writes it: 33,000원, -13,500원."""
    value = int(round(float(amount)))
    sign = "-" if value < 0 else ""
    return f"{sign}{abs(value):,}원"


def krw_short(amount: float | int) -> str:
    value = int(round(float(amount)))
    if abs(value) >= 10_000:
        man = value / 10_000.0
        text = f"{man:.1f}".rstrip("0").rstrip(".")
        return f"{text}만원"
    return f"{value:,}원"


def pct(value: float) -> str:
    return f"{value * 100:.0f}%"


# --------------------------------------------------------------------------- #
# Fingerprints. A statement's identity is its content, not its file name: a
# bank that re-sends yesterday's export must not look like a new event.
# --------------------------------------------------------------------------- #
def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical_rows(rows: Iterable[dict]) -> str:
    payload = [
        {k: rows_item.get(k) for k in ("date", "desc", "amount")}
        for rows_item in rows
    ]
    payload.sort(key=lambda r: (str(r["date"]), str(r["desc"]), str(r["amount"])))
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def rows_fingerprint(rows: Iterable[dict]) -> str:
    return sha256_text(canonical_rows(rows))[:16]


def dumps(value) -> str:
    """Stable JSON for tool output; tool messages are part of the trace."""
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=False)
