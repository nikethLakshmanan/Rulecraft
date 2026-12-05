from decimal import Decimal

import pytest
from pydantic import ValidationError

from rulecraft.schema import Condition, DraftRule, Modifier, Schedule

from conftest import make_draft, make_rule


def test_money_normalised_to_cents():
    assert make_draft(base_amount_usd=Decimal("50")).base_amount_usd == make_draft(base_amount_usd=50.0).base_amount_usd


def test_asset_uppercased():
    assert make_draft(asset=" eth ").asset == "ETH"


@pytest.mark.parametrize("kw", [
    dict(frequency="daily", day_of_week=1),
    dict(frequency="weekly", days_of_month=[1]),
    dict(frequency="monthly", day_of_week=2),
    dict(frequency="monthly", days_of_month=[31]),
    dict(frequency="monthly", days_of_month=[]),
    dict(frequency="weekly", day_of_week=7),
])
def test_bad_schedules_rejected(kw):
    with pytest.raises(ValidationError):
        Schedule(**kw)


def test_days_of_month_sorted_and_deduped():
    assert Schedule(frequency="monthly", days_of_month=[15, 1, 15]).days_of_month == [1, 15]


@pytest.mark.parametrize("lookback", [0, 91])
def test_lookback_range(lookback):
    with pytest.raises(ValidationError):
        Condition(lookback_days=lookback, operator="<=", threshold_pct=Decimal(-5))


def test_modifier_value_rules():
    with pytest.raises(ValidationError):
        Modifier(condition=Condition(lookback_days=7, operator="<=", threshold_pct=-5), action="multiply", value=None)
    with pytest.raises(ValidationError):
        Modifier(condition=Condition(lookback_days=7, operator="<=", threshold_pct=-5), action="skip", value=2)
    with pytest.raises(ValidationError):
        Modifier(condition=Condition(lookback_days=7, operator="<=", threshold_pct=-5), action="set_amount", value=-1)


def test_negative_amount_rejected():
    with pytest.raises(ValidationError):
        make_draft(base_amount_usd=Decimal(-5))


def test_extra_fields_forbidden():
    with pytest.raises(ValidationError):
        DraftRule.model_validate({"asset": "BTC", "schedule": None, "base_amount_usd": 5, "leverage": 10})


def test_rule_requires_complete_schedule():
    with pytest.raises(ValidationError):
        make_rule(schedule=Schedule(frequency="weekly"))


def test_rule_json_roundtrip():
    r = make_rule()
    assert type(r).model_validate_json(r.model_dump_json()) == r


def test_condition_matching():
    down = Condition(lookback_days=7, operator="<=", threshold_pct=Decimal(-10))
    assert down.matches(Decimal(-10)) and down.matches(Decimal(-15)) and not down.matches(Decimal(-9.9))
    up = Condition(lookback_days=30, operator=">=", threshold_pct=Decimal(20))
    assert up.matches(Decimal(20)) and not up.matches(Decimal(19))
