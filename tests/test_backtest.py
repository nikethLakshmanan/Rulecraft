import datetime as dt
from decimal import Decimal as D

from rulecraft.backtest import baseline_rule, compare, comparison_table, plot, run
from rulecraft.data import load_prices
from rulecraft.engine import decide, is_scheduled
from rulecraft.schema import Condition, Limits, Modifier, Schedule

from conftest import dip, make_rule, series


def test_is_scheduled():
    monday = dt.date(2026, 1, 5)
    assert is_scheduled(Schedule(frequency="weekly", day_of_week=0), monday)
    assert not is_scheduled(Schedule(frequency="weekly", day_of_week=1), monday)
    assert is_scheduled(Schedule(frequency="monthly", days_of_month=[5]), monday)
    assert is_scheduled(Schedule(frequency="daily"), monday)


def test_first_matching_modifier_wins():
    rule = make_rule(modifiers=[dip(7, -20, "multiply", 3), dip(7, -10, "multiply", 2)])
    d = decide(rule, lambda n: D(-25), D(0))
    assert d.amount_usd == D(30) and d.matched_modifier == 0 and d.reason == "boosted"
    d = decide(rule, lambda n: D(-12), D(0))
    assert d.amount_usd == D(20) and d.matched_modifier == 1


def test_missing_history_never_matches():
    d = decide(make_rule(modifiers=[dip()]), lambda n: None, D(0))
    assert d.amount_usd == D(10) and d.reason == "base"


def test_per_buy_cap_applied():
    rule = make_rule(modifiers=[dip(value=5)], limits=Limits(max_per_buy_usd=D(25)))
    d = decide(rule, lambda n: D(-50), D(0))
    assert d.amount_usd == D(25) and d.capped_per_buy


def test_month_cap_reduces_then_skips():
    rule = make_rule(limits=Limits(max_per_buy_usd=D(10), max_per_month_usd=D(25)))
    assert decide(rule, lambda n: None, D(20)).amount_usd == D(5)
    d = decide(rule, lambda n: None, D(25))
    assert d.amount_usd == 0 and d.reason == "skipped_by_month_cap"


def test_daily_dip_boost_buys_more_in_dip(flat_then_dip):
    rule = make_rule(modifiers=[dip(7, -10, "set_amount", 20)], limits=Limits(max_per_buy_usd=D(20)))
    res = run(rule, flat_then_dip)
    # days 30..36 are down 20% vs 7 days earlier -> boosted; day 37+ compares 80 vs 80
    assert res.boosted == 7
    assert len(res.buys) == 50
    assert res.total_invested == D(10) * 50 + D(10) * 7
    base = run(baseline_rule(rule), flat_then_dip)
    assert base.total_invested == D(500) and base.boosted == 0


def test_dip_boost_lowers_average_cost(flat_then_dip):
    rule = make_rule(modifiers=[dip(7, -10, "multiply", 3)], limits=Limits(max_per_buy_usd=D(30)))
    c = compare(rule, flat_then_dip)
    assert c.rule.avg_cost < c.baseline.avg_cost
    assert c.rule.units > c.baseline.units


def test_skip_when_up():
    prices = series([100] * 10 + [130] * 10)
    skip = Modifier(condition=Condition(lookback_days=7, operator=">=", threshold_pct=D(20)), action="skip")
    res = run(make_rule(modifiers=[skip]), prices)
    assert res.skipped_by_modifier == 7 and len(res.buys) == 13


def test_monthly_cap_across_month_boundary():
    prices = series([100] * 62, start=dt.date(2026, 1, 1))  # Jan + Feb + 3 days of March
    rule = make_rule(limits=Limits(max_per_buy_usd=D(10), max_per_month_usd=D(95)))
    res = run(rule, prices)
    # 9.5 buys allowed per month: 9 full + one $5 partial, then skips; budget resets each month
    jan = [b for b in res.buys if b.day.month == 1]
    assert sum(b.amount_usd for b in jan) == D(95) and len(jan) == 10
    assert res.skipped_by_month_cap == (31 - 10) + (28 - 10)
    assert sum(b.amount_usd for b in res.buys if b.day.month == 3) == D(30)


def test_metrics_math():
    res = run(make_rule(), series([100, 200]))
    assert res.units == D("0.15") and res.total_invested == D(20)
    assert res.avg_cost == D("133.33") and res.final_value == D("30.00") and res.return_pct == D("50.00")


def test_window_and_weekly_schedule():
    prices = series([100] * 28, start=dt.date(2026, 1, 5))  # starts Monday
    rule = make_rule(schedule=Schedule(frequency="weekly", day_of_week=0))
    assert len(run(rule, prices).buys) == 4
    assert len(run(rule, prices, start=dt.date(2026, 1, 10)).buys) == 3


def test_committed_data_backtest_is_deterministic(tmp_path):
    prices = load_prices("ETH")
    rule = make_rule(asset="ETH", schedule=Schedule(frequency="weekly", day_of_week=0), base_amount_usd=D(50),
                     modifiers=[dip(7, -8, "multiply", 2)],
                     limits=Limits(max_per_buy_usd=D(100), max_per_month_usd=D(300)))
    a, b = compare(rule, prices), compare(rule, prices)
    assert comparison_table(a) == comparison_table(b)
    assert len(prices.prices) >= 360
    assert plot(a, prices, str(tmp_path / "c.png"))
