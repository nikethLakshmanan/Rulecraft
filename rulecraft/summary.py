"""Rule -> plain English, from templates (no LLM).

The confirmation text is generated from the *structured* rule, so what the
user reads is exactly what will run, not the model's paraphrase of it.
"""

from __future__ import annotations

from decimal import Decimal

from .guardrails import GuardrailResult, Outcome
from .schema import WEEKDAYS, Condition, Modifier, Rule, Schedule


def usd(v: Decimal) -> str:
    s = f"${v:,.2f}"
    return s[:-3] if s.endswith(".00") else s


def _num(v: Decimal) -> str:
    return f"{v.normalize():f}" if v == v.to_integral() else f"{v:f}".rstrip("0")


def _ordinal(n: int) -> str:
    suffix = "th" if 11 <= n % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def describe_schedule(s: Schedule) -> str:
    if s.frequency == "daily":
        return "every day"
    if s.frequency == "weekly":
        return f"every {WEEKDAYS[s.day_of_week]}"
    return "on the " + _join([_ordinal(d) for d in s.days_of_month]) + " of each month"


def describe_condition(c: Condition, asset: str) -> str:
    period = "1 day" if c.lookback_days == 1 else f"{c.lookback_days} days"
    t = c.threshold_pct
    if c.operator == "<=":
        move = f"down {_num(-t)}% or more" if t < 0 else f"changed by at most +{_num(t)}%"
    else:
        move = f"up {_num(t)}% or more" if t > 0 else f"changed by at least {_num(t)}%"
    return f"{asset} is {move} over the last {period}"


def describe_action(m: Modifier, base: Decimal) -> str:
    if m.action == "skip":
        return "skip the buy"
    if m.action == "set_amount":
        return f"buy {usd(m.value)} instead"
    return f"buy {_num(m.value)}x ({usd(base * m.value)}) instead"


def describe_rule(rule: Rule) -> str:
    lines = [f"Buy {usd(rule.base_amount_usd)} of {rule.asset} {describe_schedule(rule.schedule)}."]
    for i, m in enumerate(rule.modifiers):
        lead = "If" if i == 0 else "Otherwise, if"
        lines.append(f"{lead} {describe_condition(m.condition, rule.asset)}, {describe_action(m, rule.base_amount_usd)}.")
    if len(rule.modifiers) > 1:
        lines.append("(Conditions are checked in this order; the first one that matches is used.)")
    lim = f"Never more than {usd(rule.limits.max_per_buy_usd)} in a single buy"
    if rule.limits.max_per_month_usd is not None:
        lim += f", or {usd(rule.limits.max_per_month_usd)} in a calendar month"
    lines.append(lim + ".")
    return "\n".join(lines)


def describe_result(result: GuardrailResult) -> str:
    if result.outcome == Outcome.reject:
        return "Can't create this rule:\n" + "\n".join(f"  - {r}" for r in result.reasons)
    if result.outcome == Outcome.needs_clarification:
        return "I need a bit more detail:\n" + "\n".join(f"  - {q}" for q in result.questions)
    assert result.rule is not None
    out = [describe_rule(result.rule)]
    if result.notes:
        out.append("\nAssumptions:\n" + "\n".join(f"  - {n}" for n in result.notes))
    if result.outcome == Outcome.needs_confirmation:
        out.append("\nThis is a high-impact rule:\n" + "\n".join(f"  - {c}" for c in result.confirm_because))
    return "\n".join(out)
