"""Monte Carlo cash-flow forecast over the next 60 days.

Ported from Solvent v1 (`docs/engine/forecast.js`, MIT). Irregular income means
the honest question is never "what will my balance be" but "how often does this
plan run out", so the engine simulates 1,200 plausible paths and reports the
10th percentile — the number a person can actually plan a life around.

Two determinism choices matter for a *watcher* that runs every month:

* **Common random numbers** — every candidate fix reads the same draws as the
  baseline, so a before/after difference is the change, not the noise.
* **Draws anchored to the calendar, not to the run** — the noise for 2027-02-05
  is the same whichever statement started the simulation. Without that, a
  statement exported a week later looks like news simply because the random
  numbers landed differently, and a diff gate built on it would cry wolf.
"""

from __future__ import annotations

from .ledger import Ledger, next_occurrences
from .util import clamp, from_day, quantile, to_day, weekday as weekday_of

DEFAULT_PATHS = 1200
DEFAULT_HORIZON = 60
DEFAULT_SEED = 20261212

_MASK = 0xFFFFFFFF


def _hash_unit(seed: int, path: int, day: int, channel: int) -> float:
    """Deterministic uniform in [0,1) for (seed, path, absolute day, channel)."""
    h = (seed * 0x9E3779B1) & _MASK
    h = (h ^ ((path + 1) * 0x85EBCA6B)) & _MASK
    h = (h ^ ((day + 7) * 0xC2B2AE35)) & _MASK
    h = (h ^ ((channel + 3) * 0x27D4EB2F)) & _MASK
    h ^= h >> 15
    h = (h * 0x2545F491) & _MASK
    h ^= h >> 13
    h = (h * 0x9E3779B1) & _MASK
    h ^= h >> 16
    return h / 4294967296.0


class DrawBank:
    """Calendar-anchored, replayable noise."""

    def __init__(self, seed: int = DEFAULT_SEED, paths: int = DEFAULT_PATHS, horizon: int = DEFAULT_HORIZON):
        self.seed = seed
        self.paths = paths
        self.horizon = horizon
        self._cache: dict[tuple[int, int], list[float]] = {}

    def channel_row(self, path: int, day: int, channels: int) -> list[float]:
        key = (path, day)
        row = self._cache.get(key)
        if row is None or len(row) < channels:
            row = [_hash_unit(self.seed, path, day, channel) for channel in range(max(channels, 10))]
            self._cache[key] = row
        return row


def make_draw_bank(paths: int = DEFAULT_PATHS, horizon: int = DEFAULT_HORIZON, seed: int = DEFAULT_SEED, channels: int = 10) -> DrawBank:
    return DrawBank(seed=seed, paths=paths, horizon=horizon)


def _bill_schedule(ledger: Ledger, start: str, horizon: int, actions: dict, bill_shifts: dict):
    schedule: list[list[dict]] = [[] for _ in range(horizon)]
    cancelled = set(actions.get("cancelled", ()))
    reduced = actions.get("reduced", {})
    start_day = to_day(start)
    for bill in ledger.recurring:
        if bill["sign"] != "out":
            continue
        if bill["id"] in cancelled:
            continue
        factor = reduced.get(bill["id"], 1.0)
        shift = bill_shifts.get(bill["id"], 0)
        for due in next_occurrences(bill, start, horizon):
            index = due + shift - start_day
            if 0 <= index < horizon:
                schedule[index].append({"id": bill["id"], "amount": bill["amount"] * factor})
    return schedule


def simulate(
    ledger: Ledger,
    *,
    paths: int = DEFAULT_PATHS,
    horizon: int = DEFAULT_HORIZON,
    start: str | None = None,
    seed: int = DEFAULT_SEED,
    start_balance: int | None = None,
    income_reliability: float | None = None,
    income_delay_mean: float = 3.2,
    actions: dict | None = None,
    bill_shifts: dict | None = None,
    daily_extra: float = 0.0,
    draws: DrawBank | None = None,
) -> dict:
    start = start or ledger.today
    start_day = to_day(start)
    actions = actions or {}
    bill_shifts = bill_shifts or {}
    balance0 = ledger.start_balance if start_balance is None else start_balance

    draws = draws or make_draw_bank(paths=paths, horizon=horizon, seed=seed)
    paths = draws.paths
    channels = 2 + 4 * max(1, len(ledger.income.get("streams", [])))

    streams = ledger.income.get("streams", [])
    bills = _bill_schedule(ledger, start, horizon, actions, bill_shifts)
    spend = ledger.spend
    weekday_mean = spend["weekday_mean"]
    weekday_zero = spend["weekday_zero"]
    multipliers = spend["multipliers"] or [1.0]
    zero_floor = 0.0 if spend["overall_daily"] > 0 else 1.0
    background_daily = ledger.income.get("background", {}).get("daily_rate", 0.0)
    import math

    curves: list[list[float]] = []
    for path in range(paths):
        balance = float(balance0)
        pending = [-1] * len(streams)
        due = [to_day(stream["next_due_date"]) for stream in streams]
        row: list[float] = []
        for d in range(horizon):
            day = start_day + d
            current_weekday = weekday_of(day)
            noise = draws.channel_row(path, day, channels)

            for bill in bills[d]:
                balance -= bill["amount"]

            for index, stream in enumerate(streams):
                u_delay = noise[4 * index]
                u_on_time = noise[4 * index + 1]
                u_amount = noise[4 * index + 2]
                u_amount2 = noise[4 * index + 3]
                if pending[index] == -1 and due[index] <= day:
                    exponential = -math.log(clamp(u_delay, 0.0001, 0.9999)) * income_delay_mean
                    delay = int(round(exponential))
                    reliability = (
                        income_reliability
                        if income_reliability is not None
                        else stream.get("reliability", 0.9)
                    )
                    if u_on_time > reliability:
                        delay += stream["interval_days"]
                    arrival = due[index] + delay
                    due[index] += int(round(stream["interval_days"]))
                    if arrival >= start_day:
                        pending[index] = arrival
                if pending[index] == day:
                    amount = max(
                        0.0,
                        stream["amount"]
                        * (1 + (u_amount + u_amount2 - 1) * 2 * stream.get("variability", 0.0) * 0.8),
                    )
                    balance += amount
                    pending[index] = -1

            if background_daily:
                balance += background_daily

            base_channel = 4 * max(1, len(streams))
            u_zero = noise[base_channel]
            u_mult = noise[base_channel + 1]
            zero_chance = clamp(weekday_zero[current_weekday] + zero_floor, 0, 0.9)
            if u_zero > zero_chance:
                mult = multipliers[int(u_mult * len(multipliers)) % len(multipliers)]
                # weekday_mean is the mean of days that *had* spending; the chance
                # of spending already accounts for the empty days.
                balance -= max(0.0, weekday_mean[current_weekday] * mult + daily_extra)

            row.append(balance)
        curves.append(row)

    return _summarise(curves, start, horizon)


def _summarise(curves: list[list[float]], start: str, horizon: int) -> dict:
    p10, p50, p90 = [], [], []
    for d in range(horizon):
        column = [row[d] for row in curves]
        p10.append(quantile(column, 0.10))
        p50.append(quantile(column, 0.50))
        p90.append(quantile(column, 0.90))

    zero_date = None
    for d in range(horizon):
        if p10[d] <= 0:
            zero_date = from_day(to_day(start) + d)
            break

    touch = sum(1 for row in curves if min(row) <= 0) / len(curves)
    safe_to_spend = max(0.0, min(p10[:7]))
    return {
        "start": start,
        "seed": DEFAULT_SEED,
        "horizon_days": horizon,
        "paths": len(curves),
        "p10": [round(v) for v in p10],
        "p50": [round(v) for v in p50],
        "p90": [round(v) for v in p90],
        "p10_zero_date": zero_date,
        "p10_zero_in_days": (to_day(zero_date) - to_day(start)) if zero_date else None,
        "prob_touch_zero": round(touch, 3),
        "p10_trough": round(min(p10)),
        "p50_end": round(p50[-1]),
        "p10_end": round(p10[-1]),
        "min_p10_7d": round(safe_to_spend),
        "safe_to_spend_7d": round(safe_to_spend),
    }


def forecast(ledger: Ledger, profile: dict | None = None, **overrides) -> dict:
    """Baseline forecast with the profile's own assumptions applied."""
    profile = profile or {}
    income = profile.get("income", {})
    result = simulate(
        ledger,
        income_reliability=income.get("reliability"),
        **overrides,
    )
    target = profile.get("monthly_savings_target_krw", 0)
    months = result["horizon_days"] / 30.44
    start_balance = ledger.start_balance
    result["start_balance"] = start_balance
    result["monthly_saving_p50"] = round((result["p50_end"] - start_balance) / months)
    result["monthly_savings_target_krw"] = target
    result["target_gap"] = round(result["monthly_saving_p50"] - target)
    return result
