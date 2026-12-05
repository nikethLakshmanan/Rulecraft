"""Deterministic rule evaluation shared by the backtester and the notifier.

Semantics (documented in the README):

1. A rule fires on scheduled days only (UTC dates).
2. Modifiers are checked in the order the user stated them; the *first* match
   wins. If none match, the base amount is used.
3. ``pct_change`` over ``lookback_days`` = price(today) / price(today - N) - 1.
   If there is no price N days back, the condition does not match.
4. The per-buy cap is applied, then the monthly cap: the buy is reduced to the
   remaining monthly budget (and skipped if the budget is exhausted).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal
from typing import Callable, Literal

from .schema import Modifier, Rule, Schedule

CENT = Decimal("0.01")
PctLookup = Callable[[int], Decimal | None]  # lookback_days -> pct change (e.g. -8.5) or None

Reason = Literal["base", "boosted", "reduced", "skipped_by_modifier", "skipped_by_month_cap"]


def is_scheduled(schedule: Schedule, day: dt.date) -> bool:
    if schedule.frequency == "daily":
        return True
    if schedule.frequency == "weekly":
        return day.weekday() == schedule.day_of_week
    return day.day in (schedule.days_of_month or [])


def scheduled_buys_per_month(schedule: Schedule) -> int:
    """Upper bound on scheduled buys in one calendar month."""
    if schedule.frequency == "daily":
        return 31
    if schedule.frequency == "weekly":
        return 5
    return len(schedule.days_of_month or [])


def apply_modifier(base: Decimal, mod: Modifier) -> Decimal:
    if mod.action == "skip":
        return Decimal(0)
    if mod.action == "multiply":
        return (base * mod.value).quantize(CENT, rounding=ROUND_DOWN)
    return mod.value  # set_amount


def possible_amounts(base: Decimal, modifiers: list[Modifier]) -> list[Decimal]:
    """Every pre-limit amount the rule could produce on some day."""
    return [base] + [apply_modifier(base, m) for m in modifiers]


@dataclass(frozen=True)
class Decision:
    amount_usd: Decimal  # 0 means no buy
    reason: Reason
    matched_modifier: int | None  # index into rule.modifiers
    pct_change: Decimal | None  # the pct change of the matched condition
    capped_per_buy: bool = False
    capped_monthly: bool = False


def decide(rule: Rule, pct_lookup: PctLookup, spent_this_month: Decimal) -> Decision:
    """Decide the buy amount for a day that is already known to be scheduled."""
    base = rule.base_amount_usd
    amount, idx, pct = base, None, None
    for i, mod in enumerate(rule.modifiers):
        change = pct_lookup(mod.condition.lookback_days)
        if change is not None and mod.condition.matches(change):
            amount, idx, pct = apply_modifier(base, mod), i, change
            break

    if amount == 0:
        return Decision(Decimal(0), "skipped_by_modifier", idx, pct)

    capped_buy = amount > rule.limits.max_per_buy_usd
    if capped_buy:
        amount = rule.limits.max_per_buy_usd

    capped_month = False
    cap = rule.limits.max_per_month_usd
    if cap is not None and spent_this_month + amount > cap:
        capped_month = True
        amount = max(Decimal(0), cap - spent_this_month)
        if amount == 0:
            return Decision(Decimal(0), "skipped_by_month_cap", idx, pct, capped_buy, True)

    reason: Reason = "base" if amount == base else ("boosted" if amount > base else "reduced")
    return Decision(amount, reason, idx, pct, capped_buy, capped_month)
