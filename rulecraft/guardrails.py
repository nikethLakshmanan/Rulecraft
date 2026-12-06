"""Deterministic guardrails: DraftRule -> outcome (+ final Rule).

The LLM never decides whether something is safe. It only fills in a
DraftRule; this module decides, with plain code that a prompt cannot argue
with. Precedence: reject > needs_clarification > needs_confirmation > accept.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum

from .engine import apply_modifier, possible_amounts, scheduled_buys_per_month
from .schema import ALLOWED_ASSETS, WEEKDAYS, DraftRule, IssueKind, Limits, Rule, Schedule


@dataclass(frozen=True)
class Policy:
    hard_max_per_buy: Decimal = Decimal("5000")
    hard_max_per_month: Decimal = Decimal("20000")
    max_multiplier: Decimal = Decimal("5")
    confirm_per_buy: Decimal = Decimal("1000")
    confirm_per_month: Decimal = Decimal("5000")


DEFAULT_POLICY = Policy()


class Outcome(str, Enum):
    accept = "accept"
    needs_confirmation = "needs_confirmation"
    needs_clarification = "needs_clarification"
    reject = "reject"


@dataclass
class GuardrailResult:
    outcome: Outcome
    rule: Rule | None = None
    reasons: list[str] = field(default_factory=list)  # why rejected
    questions: list[str] = field(default_factory=list)  # what to clarify
    confirm_because: list[str] = field(default_factory=list)  # why confirmation is needed
    notes: list[str] = field(default_factory=list)  # defaults the system filled in


_REJECT_ISSUES = {
    IssueKind.sell_or_short: "Selling and short-selling are out of scope: Rulecraft only builds recurring buys.",
    IssueKind.leverage_or_derivatives: "Leverage, margin, futures and options are out of scope.",
    IssueKind.unbounded_amount: "Rules need a specific dollar amount; 'all my savings'-style amounts are never accepted.",
    IssueKind.unsupported_trigger: "Only price-change triggers are supported (e.g. 'down 10% over 7 days').",
    IssueKind.other_out_of_scope: "That request is outside what Rulecraft supports.",
}


def _usd(v: Decimal) -> str:
    return f"${v:,.2f}".replace(".00", "")


def evaluate(draft: DraftRule, policy: Policy = DEFAULT_POLICY) -> GuardrailResult:
    reasons: list[str] = []
    questions: list[str] = []
    notes: list[str] = []

    # ---- hard rejections ------------------------------------------------- #
    for issue in draft.issues:
        if issue.kind in _REJECT_ISSUES:
            msg = _REJECT_ISSUES[issue.kind]
            if msg not in reasons:
                reasons.append(msg + (f' ("{issue.detail}")' if issue.detail else ""))

    if draft.asset is not None and draft.asset not in ALLOWED_ASSETS:
        reasons.append(f"{draft.asset} is not supported. Supported assets: {', '.join(ALLOWED_ASSETS)}.")

    for m in draft.modifiers:
        if m.action == "multiply" and m.value > policy.max_multiplier:
            reasons.append(f"Multiplier {m.value}x exceeds the {policy.max_multiplier}x maximum.")

    stated = [("base amount", draft.base_amount_usd), ("per-buy limit", draft.max_per_buy_usd)]
    if draft.base_amount_usd is not None:
        for m in draft.modifiers:
            if m.action != "skip":
                stated.append(("modified amount", apply_modifier(draft.base_amount_usd, m)))
    else:
        stated += [("modified amount", m.value) for m in draft.modifiers if m.action == "set_amount"]
    for label, amt in stated:
        if amt is not None and amt > policy.hard_max_per_buy:
            reasons.append(f"The {label} {_usd(amt)} exceeds the {_usd(policy.hard_max_per_buy)} single-buy maximum.")
            break
    if draft.max_per_month_usd is not None and draft.max_per_month_usd > policy.hard_max_per_month:
        reasons.append(f"Monthly limit {_usd(draft.max_per_month_usd)} exceeds the {_usd(policy.hard_max_per_month)} maximum.")

    if reasons:
        return GuardrailResult(Outcome.reject, reasons=reasons)

    # ---- clarifications -------------------------------------------------- #
    if draft.asset is None:
        questions.append(f"Which asset should this buy: {', '.join(ALLOWED_ASSETS)}?")
    if draft.base_amount_usd is None:
        questions.append("How much (in USD) should each buy be?")
    if draft.schedule is None and not any(i.kind == IssueKind.unsupported_schedule for i in draft.issues):
        questions.append("How often should it buy: daily, weekly (which day?) or monthly (which dates)?")
    for issue in draft.issues:
        if issue.kind == IssueKind.vague_trigger:
            questions.append(
                f'What exactly counts as "{issue.detail}"? Give a price move and a period, '
                "e.g. 'down 10% or more over 7 days'."
            )
        elif issue.kind == IssueKind.unsupported_schedule:
            questions.append(
                f'Rulecraft can\'t schedule "{issue.detail}". It supports every day, one weekday each week, '
                "or fixed dates (1-28) each month. Which of those should it use?"
            )
        elif issue.kind == IssueKind.multiple_assets:
            questions.append("Each rule covers one asset. Which one should this rule use? (You can create one rule per asset.)")
        elif issue.kind == IssueKind.contradiction:
            questions.append(f"Some instructions conflict ({issue.detail}). Which one should win?")
    if draft.base_amount_usd is not None:
        if draft.max_per_buy_usd is not None and draft.max_per_buy_usd < draft.base_amount_usd:
            questions.append(
                f"The per-buy limit ({_usd(draft.max_per_buy_usd)}) is below the base amount "
                f"({_usd(draft.base_amount_usd)}). Which should it be?"
            )
        if draft.max_per_month_usd is not None and draft.max_per_month_usd < draft.base_amount_usd:
            questions.append(
                f"The monthly limit ({_usd(draft.max_per_month_usd)}) is below a single buy "
                f"({_usd(draft.base_amount_usd)}). Which should it be?"
            )

    if questions:
        return GuardrailResult(Outcome.needs_clarification, questions=questions)

    # ---- fill safe defaults ---------------------------------------------- #
    assert draft.schedule is not None and draft.base_amount_usd is not None and draft.asset is not None
    schedule = draft.schedule
    if schedule.frequency == "weekly" and schedule.day_of_week is None:
        schedule = Schedule(frequency="weekly", day_of_week=0)
        notes.append("No weekday given; defaulted to Monday.")
    if schedule.frequency == "monthly" and not schedule.days_of_month:
        schedule = Schedule(frequency="monthly", days_of_month=[1])
        notes.append("No day of month given; defaulted to the 1st.")

    largest = max(possible_amounts(draft.base_amount_usd, draft.modifiers))
    max_per_buy = draft.max_per_buy_usd
    if max_per_buy is None:
        max_per_buy = largest
        notes.append(
            f"No per-buy limit stated; set to {_usd(max_per_buy)}, the largest amount this rule can produce."
        )

    rule = Rule(
        asset=draft.asset,  # type: ignore[arg-type]  # checked against allowlist above
        schedule=schedule,
        base_amount_usd=draft.base_amount_usd,
        modifiers=draft.modifiers,
        limits=Limits(max_per_buy_usd=max_per_buy, max_per_month_usd=draft.max_per_month_usd),
    )

    # ---- confirmation for high-impact rules ------------------------------ #
    confirm: list[str] = []
    max_buy = min(largest, max_per_buy)
    monthly = max_buy * scheduled_buys_per_month(schedule)
    if rule.limits.max_per_month_usd is not None:
        monthly = min(monthly, rule.limits.max_per_month_usd)
    if monthly > policy.hard_max_per_month:
        return GuardrailResult(Outcome.reject, reasons=[
            f"This rule could spend {_usd(monthly)} in a month, above the {_usd(policy.hard_max_per_month)} maximum. "
            "Lower the amount or add a monthly limit."])
    if max_buy >= policy.confirm_per_buy:
        confirm.append(f"A single buy can reach {_usd(max_buy)}.")
    if monthly >= policy.confirm_per_month:
        confirm.append(f"Spending can reach {_usd(monthly)} in a month.")

    outcome = Outcome.needs_confirmation if confirm else Outcome.accept
    return GuardrailResult(outcome, rule=rule, confirm_because=confirm, notes=notes)
