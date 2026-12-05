import datetime as dt
from decimal import Decimal

import pytest

from rulecraft.data import PriceSeries
from rulecraft.schema import Condition, DraftRule, Limits, Modifier, Rule, Schedule

D = Decimal


def make_draft(**kw):
    base = dict(asset="ETH", schedule=Schedule(frequency="weekly", day_of_week=0), base_amount_usd=D(50),
                modifiers=[], max_per_buy_usd=None, max_per_month_usd=None, issues=[])
    base.update(kw)
    return DraftRule(**base)


def dip(lookback=7, threshold=-8, action="multiply", value=2):
    return Modifier(condition=Condition(lookback_days=lookback, operator="<=", threshold_pct=D(threshold)),
                    action=action, value=None if value is None else D(value))


def make_rule(**kw):
    base = dict(asset="BTC", schedule=Schedule(frequency="daily"), base_amount_usd=D(10), modifiers=[],
                limits=Limits(max_per_buy_usd=D(1000)))
    base.update(kw)
    return Rule(**base)


def series(prices, start=dt.date(2026, 1, 1), asset="BTC"):
    return PriceSeries(asset, {start + dt.timedelta(days=i): D(str(p)) for i, p in enumerate(prices)})


@pytest.fixture
def flat_then_dip():
    # 30 days at 100, then 10 days at 80 (a 20% drop), then 10 days at 100
    return series([100] * 30 + [80] * 10 + [100] * 10)
