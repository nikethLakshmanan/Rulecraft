"""Alert mode: evaluate a rule for one day and tell the user what to buy.

Rulecraft never places trades. Instead of executing, it sends a notification
("Buy $100 of ETH today: ETH is down 9.2% over 7 days") and the user decides.
Month-to-date spend is reconstructed by replaying the rule from the 1st of the
month, assuming the user followed earlier alerts, so no state file is needed.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import urllib.request
from dataclasses import dataclass
from decimal import Decimal

from .backtest import run
from .data import PriceSeries
from .engine import Decision, decide, is_scheduled
from .schema import Rule
from .summary import describe_condition, usd


@dataclass(frozen=True)
class Alert:
    day: dt.date
    should_buy: bool
    amount_usd: Decimal
    message: str
    decision: Decision | None


def check(rule: Rule, prices: PriceSeries, day: dt.date | None = None) -> Alert:
    day = day or prices.dates[-1]
    if day not in prices.prices:
        raise ValueError(f"No price for {day}; refresh data first")
    if not is_scheduled(rule.schedule, day):
        return Alert(day, False, Decimal(0), f"{day}: no {rule.asset} buy scheduled today.", None)

    month_start = day.replace(day=1)
    spent = Decimal(0)
    if day > month_start:
        spent = run(rule, prices, month_start, day - dt.timedelta(days=1)).total_invested

    d = decide(rule, lambda n: prices.pct_change(day, n), spent)
    price = usd(prices.prices[day])
    why = ""
    if d.matched_modifier is not None:
        cond = rule.modifiers[d.matched_modifier].condition
        why = f" ({describe_condition(cond, rule.asset)}: {d.pct_change:+.1f}%)"

    if d.amount_usd == 0:
        cause = "monthly limit reached" if d.reason == "skipped_by_month_cap" else "skip condition met"
        msg = f"{day}: skip today's {rule.asset} buy, {cause}{why}. Price {price}."
        return Alert(day, False, Decimal(0), msg, d)

    tag = {"boosted": "BOOSTED ", "reduced": "REDUCED "}.get(d.reason, "")
    extras = []
    if d.capped_per_buy:
        extras.append("capped by per-buy limit")
    if d.capped_monthly:
        extras.append("reduced to stay under monthly limit")
    tail = f" [{'; '.join(extras)}]" if extras else ""
    msg = f"{day}: {tag}buy {usd(d.amount_usd)} of {rule.asset} at ~{price}{why}{tail}."
    return Alert(day, True, d.amount_usd, msg, d)


def send(alert: Alert, url: str | None = None) -> str:
    """Print the alert and, if a webhook URL is configured, POST it there.

    RULECRAFT_NOTIFY_URL may be an ntfy.sh topic URL (plain-text body) or a
    Slack/Discord-style incoming webhook (JSON body).
    """
    url = url or os.environ.get("RULECRAFT_NOTIFY_URL")
    if not url:
        return "console"
    if "ntfy" in url:
        body, ctype = alert.message.encode(), "text/plain"
    else:
        body, ctype = json.dumps({"text": alert.message, "content": alert.message}).encode(), "application/json"
    req = urllib.request.Request(url, data=body, headers={"Content-Type": ctype}, method="POST")
    with urllib.request.urlopen(req, timeout=15):
        pass
    return "webhook"
