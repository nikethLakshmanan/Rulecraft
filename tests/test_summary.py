from decimal import Decimal as D

from rulecraft.guardrails import evaluate
from rulecraft.schema import Condition, Limits, Modifier, Schedule
from rulecraft.summary import describe_result, describe_rule

from conftest import dip, make_draft, make_rule


def test_spec_example_1_summary():
    r = evaluate(make_draft(modifiers=[dip(7, -8, "multiply", 2)], max_per_month_usd=D(300)))
    text = describe_result(r)
    assert "Buy $50 of ETH every Monday." in text
    assert "If ETH is down 8% or more over the last 7 days, buy 2x ($100) instead." in text
    assert "Never more than $100 in a single buy, or $300 in a calendar month." in text
    assert "No per-buy limit stated" in text


def test_monthly_and_skip_wording():
    skip = Modifier(condition=Condition(lookback_days=30, operator=">=", threshold_pct=D(20)), action="skip")
    rule = make_rule(asset="SOL", schedule=Schedule(frequency="monthly", days_of_month=[1, 15]),
                     base_amount_usd=D(100), modifiers=[skip], limits=Limits(max_per_buy_usd=D(100)))
    text = describe_rule(rule)
    assert "on the 1st and 15th of each month" in text
    assert "If SOL is up 20% or more over the last 30 days, skip the buy." in text


def test_multiple_modifiers_explain_order():
    rule = make_rule(modifiers=[dip(7, -20, "multiply", 3), dip(7, -10, "multiply", 2)])
    text = describe_rule(rule)
    assert "Otherwise, if" in text and "first one that matches" in text


def test_set_amount_and_cents():
    rule = make_rule(base_amount_usd=D("12.5"), modifiers=[dip(1, -5, "set_amount", "20")])
    text = describe_rule(rule)
    assert "Buy $12.50 of BTC every day." in text and "buy $20 instead" in text and "last 1 day" in text


def test_rejection_and_clarification_text():
    from rulecraft.schema import Issue, IssueKind
    assert "Can't create" in describe_result(evaluate(make_draft(asset="DOGE")))
    r = evaluate(make_draft(base_amount_usd=None, issues=[Issue(kind=IssueKind.vague_trigger, detail="when it's low")]))
    assert "more detail" in describe_result(r)
