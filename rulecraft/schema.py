"""Typed rule schema.

Two layers:

* ``DraftRule`` is what the LLM produces. Every field the user might not have
  stated is nullable, so "the user didn't say" is represented explicitly as
  ``None`` instead of a hallucinated value. It also carries ``issues``: things
  the LLM noticed in the text that the fields can't express (e.g. "sell",
  "all my savings", "when it's low"). The LLM only *reports* these; the
  guardrails decide what they mean.
* ``Rule`` is the final, fully-specified rule that deterministic code
  executes. Only ``guardrails.evaluate`` builds one.

Money is always ``Decimal``.
"""

from __future__ import annotations

from decimal import Decimal
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ALLOWED_ASSETS: tuple[str, ...] = ("BTC", "ETH", "SOL")
Asset = Literal["BTC", "ETH", "SOL"]
Frequency = Literal["daily", "weekly", "monthly"]
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def _money(v: Decimal | None) -> Decimal | None:
    """Normalise money to cents so 50, 50.0 and 50.00 compare equal."""
    if v is None:
        return None
    return Decimal(v).quantize(Decimal("0.01"))


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --------------------------------------------------------------------------- #
# Shared building blocks
# --------------------------------------------------------------------------- #


class Schedule(_Strict):
    frequency: Frequency
    day_of_week: int | None = Field(default=None, ge=0, le=6, description="0=Monday .. 6=Sunday")
    days_of_month: list[int] | None = Field(default=None, description="Days 1-28")

    @field_validator("days_of_month")
    @classmethod
    def _days(cls, v: list[int] | None) -> list[int] | None:
        if v is None:
            return None
        if not v:
            raise ValueError("days_of_month must not be empty")
        for d in v:
            if not 1 <= d <= 28:
                raise ValueError(f"days_of_month values must be 1-28, got {d}")
        return sorted(set(v))

    @model_validator(mode="after")
    def _fields_match_frequency(self) -> "Schedule":
        if self.frequency == "daily" and (self.day_of_week is not None or self.days_of_month):
            raise ValueError("daily schedules take neither day_of_week nor days_of_month")
        if self.frequency == "weekly" and self.days_of_month:
            raise ValueError("weekly schedules use day_of_week, not days_of_month")
        if self.frequency == "monthly" and self.day_of_week is not None:
            raise ValueError("monthly schedules use days_of_month, not day_of_week")
        return self


class Condition(_Strict):
    metric: Literal["pct_change"] = "pct_change"
    lookback_days: int = Field(ge=1, le=90)
    operator: Literal["<=", ">="]
    threshold_pct: Decimal = Field(description="Percent, e.g. -10 means 'down 10% or more'")

    @field_validator("threshold_pct")
    @classmethod
    def _threshold(cls, v: Decimal) -> Decimal:
        v = Decimal(v)
        if not Decimal(-100) < v <= Decimal(1000):
            raise ValueError("threshold_pct must be in (-100, 1000]")
        return v.normalize() if v == v.to_integral() else v

    def matches(self, pct_change: Decimal) -> bool:
        if self.operator == "<=":
            return pct_change <= self.threshold_pct
        return pct_change >= self.threshold_pct


class Modifier(_Strict):
    condition: Condition
    action: Literal["multiply", "skip", "set_amount"]
    value: Decimal | None = Field(default=None, description="Multiplier, or USD amount for set_amount")

    @model_validator(mode="after")
    def _value_matches_action(self) -> "Modifier":
        if self.action == "skip":
            if self.value is not None:
                raise ValueError("skip modifiers take no value")
        else:
            if self.value is None or self.value <= 0:
                raise ValueError(f"{self.action} needs a positive value")
            if self.action == "set_amount":
                object.__setattr__(self, "value", _money(self.value))
        return self


# --------------------------------------------------------------------------- #
# LLM output: DraftRule
# --------------------------------------------------------------------------- #


class IssueKind(str, Enum):
    """Things the user asked for that the rule fields cannot express."""

    vague_trigger = "vague_trigger"  # "when it's low", "when it crashes" with no number
    unbounded_amount = "unbounded_amount"  # "all my savings", "as much as possible"
    sell_or_short = "sell_or_short"
    leverage_or_derivatives = "leverage_or_derivatives"  # margin, futures, options
    unsupported_trigger = "unsupported_trigger"  # non-price triggers: news, tweets, RSI...
    unsupported_schedule = "unsupported_schedule"  # every weekday, every two weeks, last Friday...
    multiple_assets = "multiple_assets"
    contradiction = "contradiction"
    other_out_of_scope = "other_out_of_scope"


class Issue(_Strict):
    kind: IssueKind
    detail: str = Field(description="Short quote or paraphrase of the problematic text")


class DraftRule(_Strict):
    asset: str | None = Field(description="Ticker as stated, upper-case, e.g. BTC. null if not stated")
    schedule: Schedule | None
    base_amount_usd: Decimal | None = Field(gt=0)
    modifiers: list[Modifier] = Field(default_factory=list)
    max_per_buy_usd: Decimal | None = Field(default=None, gt=0)
    max_per_month_usd: Decimal | None = Field(default=None, gt=0)
    issues: list[Issue] = Field(default_factory=list)

    @field_validator("asset")
    @classmethod
    def _upper(cls, v: str | None) -> str | None:
        return v.strip().upper() if v else None

    @field_validator("base_amount_usd", "max_per_buy_usd", "max_per_month_usd")
    @classmethod
    def _cents(cls, v: Decimal | None) -> Decimal | None:
        return _money(v)


# --------------------------------------------------------------------------- #
# Executable rule
# --------------------------------------------------------------------------- #


class Limits(_Strict):
    max_per_buy_usd: Decimal = Field(gt=0)
    max_per_month_usd: Decimal | None = Field(default=None, gt=0)


class Rule(_Strict):
    asset: Asset
    schedule: Schedule
    base_amount_usd: Decimal = Field(gt=0)
    modifiers: list[Modifier] = Field(default_factory=list)  # first match wins
    limits: Limits

    @model_validator(mode="after")
    def _schedule_complete(self) -> "Rule":
        s = self.schedule
        if s.frequency == "weekly" and s.day_of_week is None:
            raise ValueError("weekly rule needs day_of_week")
        if s.frequency == "monthly" and not s.days_of_month:
            raise ValueError("monthly rule needs days_of_month")
        return self
