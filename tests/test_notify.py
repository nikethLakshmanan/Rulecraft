import datetime as dt
from decimal import Decimal as D

from rulecraft.notify import check
from rulecraft.schema import Limits, Schedule

from conftest import dip, make_rule, series


def test_boosted_alert(flat_then_dip):
    rule = make_rule(modifiers=[dip(7, -10, "multiply", 2)], limits=Limits(max_per_buy_usd=D(20)))
    a = check(rule, flat_then_dip, dt.date(2026, 1, 31))
    assert a.should_buy and a.amount_usd == D(20) and "BOOSTED" in a.message and "-20.0%" in a.message


def test_not_scheduled():
    rule = make_rule(schedule=Schedule(frequency="weekly", day_of_week=0))
    a = check(rule, series([100] * 10, start=dt.date(2026, 1, 6)), dt.date(2026, 1, 6))  # Tuesday
    assert not a.should_buy and "no BTC buy scheduled" in a.message


def test_month_to_date_spend_respected():
    rule = make_rule(limits=Limits(max_per_buy_usd=D(10), max_per_month_usd=D(45)))
    prices = series([100] * 10)
    assert check(rule, prices, dt.date(2026, 1, 5)).amount_usd == D(5)
    a = check(rule, prices, dt.date(2026, 1, 6))
    assert not a.should_buy and "monthly limit" in a.message


def test_defaults_to_latest_day():
    assert check(make_rule(), series([100] * 3)).day == dt.date(2026, 1, 3)
