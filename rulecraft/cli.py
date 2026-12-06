"""Rulecraft CLI.

    rulecraft "Buy $50 of ETH every Monday, double it if ETH is down 8% that week"
    rulecraft backtest rules/eth.json --chart eth.png
    rulecraft check rules/eth.json          # today's buy alert (never trades)
    rulecraft refresh-data
"""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path
from typing import Optional

import typer

from .backtest import compare, comparison_table, plot
from .data import COINGECKO_IDS, load_prices, refresh
from .guardrails import Outcome
from .schema import Rule
from .summary import describe_result, describe_rule

app = typer.Typer(add_completion=False, help="Plain-English crypto strategy builder. LLM translates, code decides.")
SUBCOMMANDS = {"compile", "backtest", "check", "refresh-data"}


def _load_rule(path: Path) -> Rule:
    return Rule.model_validate_json(path.read_text())


def _show_backtest(rule: Rule, start: Optional[str], end: Optional[str], chart: Optional[Path]) -> None:
    prices = load_prices(rule.asset)
    c = compare(rule, prices, dt.date.fromisoformat(start) if start else None, dt.date.fromisoformat(end) if end else None)
    typer.echo("\n" + comparison_table(c))
    if chart:
        typer.echo(f"\nChart written to {plot(c, prices, str(chart))}")


@app.command("compile")
def compile_cmd(
    strategy: str = typer.Argument(..., help="Your strategy in plain English"),
    model: Optional[str] = typer.Option(None, help="Claude model (default: $RULECRAFT_MODEL or claude-opus-5-5)"),
    mode: str = typer.Option("tool", help="tool (structured tool call) or json (free-form JSON)"),
    retry: bool = typer.Option(True, help="Retry once with the validation error fed back"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Confirm without prompting"),
    save: Optional[Path] = typer.Option(None, help="Where to save the confirmed rule JSON"),
    backtest: bool = typer.Option(True, help="Backtest the confirmed rule"),
    chart: Optional[Path] = typer.Option(None, help="Write a PNG chart of the backtest"),
    show_draft: bool = typer.Option(False, "--show-draft", help="Print the LLM's raw draft rule"),
) -> None:
    """Compile a plain-English strategy into a checked rule, confirm it, and backtest it."""
    from .compiler import Compiler
    from .pipeline import process

    import anthropic

    from .pipeline import Turn, with_answers

    try:
        compiler = Compiler(model=model, mode=mode, retry=retry)  # type: ignore[arg-type]
        turns: list[Turn] = []
        p = process(strategy, compiler)
        # Interactive clarification: answer the questions instead of retyping the strategy.
        while p.outcome == Outcome.needs_clarification and not yes and len(turns) < 3 and sys.stdin.isatty():
            typer.echo("\n" + describe_result(p.result))
            answer = typer.prompt("\nYour answer (blank to stop)", default="", show_default=False).strip()
            if not answer:
                break
            turns.append(Turn(p.result.questions, answer))
            p = process(with_answers(strategy, turns), compiler)
    except TypeError as e:
        if "authentication" not in str(e):
            raise
        typer.echo("No Claude API credentials found. Set ANTHROPIC_API_KEY (or run `ant auth login`).", err=True)
        raise typer.Exit(code=4)
    except anthropic.AuthenticationError:
        typer.echo("Claude API authentication failed. Set ANTHROPIC_API_KEY (or run `ant auth login`).", err=True)
        raise typer.Exit(code=4)
    except anthropic.APIConnectionError as e:
        typer.echo(f"Could not reach the Claude API: {e}", err=True)
        raise typer.Exit(code=4)
    except anthropic.APIStatusError as e:
        typer.echo(f"Claude API error ({e.status_code}): {e.message}", err=True)
        raise typer.Exit(code=4)
    if show_draft and p.compiled.draft is not None:
        typer.echo(p.compiled.draft.model_dump_json(indent=2) + "\n")

    labels = {
        Outcome.accept: "ACCEPTED",
        Outcome.needs_confirmation: "NEEDS CONFIRMATION",
        Outcome.needs_clarification: "NEEDS CLARIFICATION",
        Outcome.reject: "REJECTED",
    }
    typer.echo(f"[{labels[p.outcome]}]  ({p.compiled.latency_s:.1f}s, ${p.compiled.cost_usd:.4f}, {compiler.model})\n")
    typer.echo(describe_result(p.result))

    if p.outcome in (Outcome.reject, Outcome.needs_clarification):
        raise typer.Exit(code=1 if p.outcome == Outcome.reject else 2)

    rule = p.result.rule
    assert rule is not None
    if not yes:
        if p.outcome == Outcome.needs_confirmation:
            answer = typer.prompt("\nType 'yes' to confirm this high-impact rule", default="no")
            ok = answer.strip().lower() == "yes"
        else:
            ok = typer.confirm("\nIs this what you meant?", default=True)
        if not ok:
            typer.echo("Not saved. Rephrase your strategy and try again.")
            raise typer.Exit(code=3)

    save = save or Path("rules") / f"{rule.asset.lower()}-{dt.datetime.now():%Y%m%d-%H%M%S}.json"
    save.parent.mkdir(parents=True, exist_ok=True)
    save.write_text(rule.model_dump_json(indent=2))
    typer.echo(f"\nSaved rule to {save}. Get buy alerts with: rulecraft check {save}")
    if backtest:
        _show_backtest(rule, None, None, chart)


@app.command("backtest")
def backtest_cmd(
    rule_path: Path = typer.Argument(..., exists=True, help="Rule JSON saved by `rulecraft`"),
    start: Optional[str] = typer.Option(None, help="YYYY-MM-DD"),
    end: Optional[str] = typer.Option(None, help="YYYY-MM-DD"),
    chart: Optional[Path] = typer.Option(None, help="Write a PNG chart"),
) -> None:
    """Backtest a saved rule against a plain recurring buy."""
    rule = _load_rule(rule_path)
    typer.echo(describe_rule(rule))
    _show_backtest(rule, start, end, chart)


@app.command("check")
def check_cmd(
    rule_path: Path = typer.Argument(..., exists=True),
    date: Optional[str] = typer.Option(None, help="Evaluate as of this date (default: latest price)"),
    refresh_data: bool = typer.Option(False, "--refresh", help="Fetch the latest prices first"),
    notify_url: Optional[str] = typer.Option(None, envvar="RULECRAFT_NOTIFY_URL", help="ntfy/Slack/Discord webhook"),
) -> None:
    """Alert mode: say whether (and how much) to buy today. Never places a trade."""
    from .notify import check, send

    rule = _load_rule(rule_path)
    prices = refresh(rule.asset) if refresh_data else load_prices(rule.asset)
    alert = check(rule, prices, dt.date.fromisoformat(date) if date else None)
    typer.echo(alert.message)
    if notify_url:
        send(alert, notify_url)
        typer.echo("(sent to webhook)")


@app.command("refresh-data")
def refresh_cmd() -> None:
    """Fetch the last 365 days of daily prices from CoinGecko into data/."""
    for asset in COINGECKO_IDS:
        s = refresh(asset)
        typer.echo(f"{asset}: {len(s.prices)} days, {s.dates[0]} to {s.dates[-1]}")


def main() -> None:
    # `rulecraft "<strategy>"` is shorthand for `rulecraft compile "<strategy>"`.
    args = sys.argv[1:]
    if args and args[0] not in SUBCOMMANDS and not args[0].startswith("-"):
        sys.argv.insert(1, "compile")
    app()


if __name__ == "__main__":
    main()
