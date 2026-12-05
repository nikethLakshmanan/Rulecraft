"""Day-by-day backtest of a Rule vs. a plain recurring buy. No LLM involved."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal

from .data import PriceSeries
from .engine import Decision, decide, is_scheduled
from .schema import Limits, Rule

UNITS_Q = Decimal("0.00000001")


@dataclass(frozen=True)
class Buy:
    day: dt.date
    price: Decimal
    amount_usd: Decimal
    units: Decimal
    decision: Decision


@dataclass
class BacktestResult:
    label: str
    start: dt.date
    end: dt.date
    buys: list[Buy] = field(default_factory=list)
    skipped_by_modifier: int = 0
    skipped_by_month_cap: int = 0
    per_buy_cap_hits: int = 0
    month_cap_hits: int = 0
    final_price: Decimal = Decimal(0)

    @property
    def total_invested(self) -> Decimal:
        return sum((b.amount_usd for b in self.buys), Decimal(0))

    @property
    def units(self) -> Decimal:
        return sum((b.units for b in self.buys), Decimal(0))

    @property
    def avg_cost(self) -> Decimal | None:
        return (self.total_invested / self.units).quantize(Decimal("0.01")) if self.units else None

    @property
    def final_value(self) -> Decimal:
        return (self.units * self.final_price).quantize(Decimal("0.01"))

    @property
    def return_pct(self) -> Decimal | None:
        if not self.total_invested:
            return None
        return ((self.final_value / self.total_invested - 1) * 100).quantize(Decimal("0.01"))

    @property
    def boosted(self) -> int:
        return sum(1 for b in self.buys if b.decision.reason == "boosted")

    @property
    def reduced(self) -> int:
        return sum(1 for b in self.buys if b.decision.reason == "reduced")


def baseline_rule(rule: Rule) -> Rule:
    """Same asset, schedule and base amount; no modifiers, no extra limits."""
    return Rule(
        asset=rule.asset,
        schedule=rule.schedule,
        base_amount_usd=rule.base_amount_usd,
        modifiers=[],
        limits=Limits(max_per_buy_usd=rule.base_amount_usd),
    )


def run(
    rule: Rule,
    prices: PriceSeries,
    start: dt.date | None = None,
    end: dt.date | None = None,
    label: str = "rule",
) -> BacktestResult:
    days = prices.window(start, end)
    if not days:
        raise ValueError("No price data in the requested window")
    res = BacktestResult(label=label, start=days[0], end=days[-1], final_price=prices.prices[days[-1]])
    month_key, spent = None, Decimal(0)

    for day in days:
        if (day.year, day.month) != month_key:
            month_key, spent = (day.year, day.month), Decimal(0)
        if not is_scheduled(rule.schedule, day):
            continue
        d = decide(rule, lambda n, day=day: prices.pct_change(day, n), spent)
        res.per_buy_cap_hits += d.capped_per_buy
        res.month_cap_hits += d.capped_monthly
        if d.reason == "skipped_by_modifier":
            res.skipped_by_modifier += 1
            continue
        if d.reason == "skipped_by_month_cap":
            res.skipped_by_month_cap += 1
            continue
        price = prices.prices[day]
        res.buys.append(Buy(day, price, d.amount_usd, (d.amount_usd / price).quantize(UNITS_Q), d))
        spent += d.amount_usd
    return res


@dataclass
class Comparison:
    rule: BacktestResult
    baseline: BacktestResult


def compare(rule: Rule, prices: PriceSeries, start: dt.date | None = None, end: dt.date | None = None) -> Comparison:
    return Comparison(
        rule=run(rule, prices, start, end, label="Your rule"),
        baseline=run(baseline_rule(rule), prices, start, end, label="Plain recurring buy"),
    )


def _fmt(v: Decimal | None, money: bool = True, pct: bool = False) -> str:
    if v is None:
        return "n/a"
    if pct:
        return f"{v:+.2f}%"
    if not money:
        return f"{v:.6f}"
    return f"-${-v:,.2f}" if v < 0 else f"${v:,.2f}"


def comparison_rows(c: Comparison) -> list[tuple[str, str, str, str]]:
    """(metric, rule, baseline, difference) rows comparing rule vs baseline."""
    r, b = c.rule, c.baseline
    rows = [
        ("Total invested", _fmt(r.total_invested), _fmt(b.total_invested), _fmt(r.total_invested - b.total_invested)),
        ("Units acquired", _fmt(r.units, False), _fmt(b.units, False), _fmt(r.units - b.units, False)),
        ("Average cost / unit", _fmt(r.avg_cost), _fmt(b.avg_cost),
         _fmt(r.avg_cost - b.avg_cost) if r.avg_cost and b.avg_cost else "n/a"),
        ("Final value", _fmt(r.final_value), _fmt(b.final_value), _fmt(r.final_value - b.final_value)),
        ("Return", _fmt(r.return_pct, pct=True), _fmt(b.return_pct, pct=True),
         f"{r.return_pct - b.return_pct:+.2f} pts" if r.return_pct is not None and b.return_pct is not None else "n/a"),
        ("Buys made", str(len(r.buys)), str(len(b.buys)), f"{len(r.buys) - len(b.buys):+d}"),
        ("Boosted buys", str(r.boosted), "0", ""),
        ("Reduced buys", str(r.reduced), "0", ""),
        ("Skipped by condition", str(r.skipped_by_modifier), "0", ""),
        ("Per-buy cap hits", str(r.per_buy_cap_hits), "0", ""),
        ("Monthly cap hits", str(r.month_cap_hits), "0", ""),
    ]
    return rows


def comparison_table(c: Comparison) -> str:
    """Markdown table comparing rule vs baseline."""
    r, rows = c.rule, comparison_rows(c)
    out = [f"Backtest {r.start} to {r.end} (final price {_fmt(r.final_price)})", "",
           "| Metric | Your rule | Plain recurring buy | Difference |", "|---|---:|---:|---:|"]
    out += [f"| {a} | {x} | {y} | {z} |" for a, x, y, z in rows]
    return "\n".join(out)


def figure(c: Comparison, prices: PriceSeries):
    """Matplotlib figure: price line with buy markers sized by amount."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.ticker

    days = prices.window(c.rule.start, c.rule.end)
    fig, ax = plt.subplots(figsize=(11, 4.5), dpi=150)
    ax.plot(days, [float(prices.prices[d]) for d in days], color="#5b6b7f", linewidth=1.2, label=f"{prices.asset} price")
    base_amt = c.baseline.buys[0].amount_usd if c.baseline.buys else Decimal(1)
    colors = {"boosted": "#d1495b", "reduced": "#edae49", "base": "#00798c"}
    for reason, color in colors.items():
        pts = [b for b in c.rule.buys if b.decision.reason == reason]
        if pts:
            ax.scatter([b.day for b in pts], [float(b.price) for b in pts],
                       s=[18 * float(b.amount_usd / base_amt) for b in pts], color=color, alpha=0.75,
                       label=f"{reason} buy ({len(pts)})", zorder=3, edgecolors="white", linewidths=0.5)
    ax.set_ylabel("USD")
    ax.set_title(f"{prices.asset}: rule buys (marker size = amount)")
    ax.legend(loc="lower left", frameon=False, fontsize=8)
    ax.yaxis.set_major_formatter(matplotlib.ticker.StrMethodFormatter("${x:,.0f}"))
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    return fig


def plot(c: Comparison, prices: PriceSeries, path: str) -> str:
    """Write the chart to a PNG. Returns the path written."""
    import matplotlib.pyplot as plt

    fig = figure(c, prices)
    fig.savefig(path)
    plt.close(fig)
    return path
