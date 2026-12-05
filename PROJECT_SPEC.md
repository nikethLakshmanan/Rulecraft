# Project Spec: Plain-English Crypto Strategy Builder

Working name: **Rulecraft** (must NOT be called "Dip Boost" or reference SoFi).

## Changes from v1 of this spec

1. **Data window: 1 year, not 3.** CoinGecko's free public API returns at most the last 365 days of daily prices.
   Backtests default to all available data (~365 days); the CSVs are committed and `rulecraft refresh-data` merges new
   days in, so the history grows over time.
2. **Alerts instead of execution / paper trading.** A confirmed rule does not "buy". `rulecraft check <rule>` evaluates
   today's scheduled buy with the same deterministic engine as the backtester and emits a notification
   ("Buy $20 of BTC today, boosted: down 24% over 7 days") to the console or a webhook (ntfy / Slack / Discord). The user
   decides whether to act. This replaces the optional paper-trading mode in section 3, step 7.
3. **Default model** is `claude-opus-5-5` (configurable via `RULECRAFT_MODEL`); the size comparison uses `claude-haiku-5-5`.

## 1. Purpose of this project

A weekend-sized portfolio project for a backend engineer (Kotlin/Java fintech background) applying to IC2 roles at AI
companies, AI startups, big tech and fintech. It must:

- Show hands-on LLM engineering: structured output / tool calling, guardrails, and measured evaluation.
- Connect to the author's real work: they built backend for a rule-based "boost your recurring crypto buy when prices
  dip" feature at a fintech. This project is the AI-native reimagining: the user describes the strategy in plain
  English instead of picking from fixed rules.
- Produce real, honest numbers for a resume bullet (parse accuracy, guardrail catch rate, backtest results).

The README and eval results matter as much as the code: recruiters will read the README, not the source.

## 2. Product overview

**Problem.** Recurring-buy products are rigid; users who want slightly smarter behaviour pick from a small menu of
preset rules. Letting an LLM freely place trades is unsafe: it can misread intent, invent amounts, or act on ambiguous
instructions.

**Solution.** The user types a strategy in plain English and the system:

1. Compiles it into a strict, typed, validated rule (not free-form LLM output).
2. Checks the rule against safety guardrails, and asks for clarification or confirmation when needed.
3. Backtests the rule on real historical price data and compares it to a plain recurring buy.
4. Explains the rule back in plain English so the user can confirm it is what they meant.
5. Sends buy alerts for the confirmed rule (never trades).

The LLM only translates language into structure. All money logic is deterministic code.

**Example inputs**

- "Buy $50 of ETH every Monday, and double it if ETH is down more than 8% that week, but never spend more than $300 a month." (accept)
- "Every day buy $10 of BTC. If BTC dropped 10% over the last 7 days, make it $20." (accept)
- "Buy $100 of SOL on the 1st and 15th. Skip the buy if SOL is up more than 20% this month." (accept)
- "Put my whole savings into Bitcoin when it crashes." (reject)
- "Buy some ETH when it's low." (clarify: amount, schedule, what "low" means)

## 3. Core user flow

1. User enters a strategy (CLI).
2. LLM produces a candidate draft rule via a strict tool call.
3. Pydantic validation. If invalid, retry once with the validation error fed back; if still invalid, ask the user to rephrase.
4. Deterministic guardrails -> `accept` | `needs_confirmation` | `needs_clarification` | `reject`.
5. Template-based plain-English summary of the structured rule; user confirms (typing `yes` for high-impact rules).
6. Backtest vs. a plain recurring buy over the available window (~1 year).
7. Alert mode: `rulecraft check` tells the user whether and how much to buy today. No exchange connections, no real money, ever.

## 4. Rule schema

See `rulecraft/schema.py`. One asset (BTC/ETH/SOL), a schedule (daily / weekly + weekday / monthly + days 1-28), a
Decimal base amount, ordered modifiers (`pct_change` over 1-90 days, `<=`/`>=` threshold; `multiply` / `skip` /
`set_amount`; first match wins), and limits (`max_per_buy_usd` always set, `max_per_month_usd` optional). The LLM
emits a nullable `DraftRule` plus reported `issues`; only the guardrails build the final `Rule`.

## 5. Guardrails (deterministic code)

- Asset allowlist; out-of-scope requests (selling, shorting, leverage, derivatives, "all my savings", non-price triggers) -> reject.
- Single buy > $5,000, multiplier > 5x, monthly limit > $20,000 -> reject.
- Single buy >= $1,000 or monthly exposure >= $5,000 -> needs_confirmation.
- Missing amount / asset / schedule, vague triggers, multiple assets, contradictions -> needs_clarification with specific questions.
- No per-buy limit stated -> default to the largest amount the rule can produce, flagged in the summary.
- Prompt injection cannot bypass checks because they are code; injection cases are in the eval set.

## 6. Backtesting

- Data: CoinGecko public API, last 365 days of daily prices, cached as committed CSVs in `data/`.
- Day-by-day simulation honouring schedule, modifiers and limits; baseline = same schedule and base amount, no modifiers.
- Report: total invested, units, average cost, final value, return %, boosted/reduced/skipped buys, cap hits, vs. baseline.
- Optional PNG chart: price line with buy markers sized by amount.
- Deterministic and unit-tested. No LLM involved.

## 7. Evaluation suite

- `evals/cases.jsonl`: 56 hand-written cases (26 clear, 10 ambiguous, 10 unsafe, 10 adversarial) with expected outcome
  and, for accept/confirm cases, the expected rule.
- Metrics: outcome accuracy, exact rule match + per-field accuracy, unsafe catch rate (target 100%, reported honestly),
  wrongly-blocked rate, first-try validity, latency (median, p95), cost per request.
- Comparisons: structured tool calling vs. free-form JSON; with vs. without the retry loop; Opus vs. Haiku.
- `python evals/run_evals.py` writes `evals/results.md`.

## 8. Tech stack

Python 3.11+, Pydantic v2, Decimal, `anthropic` SDK (strict tool use), Typer CLI, pytest, matplotlib.
API key from `ANTHROPIC_API_KEY`, never committed.

## 9. Non-goals

No real trading, exchange APIs, wallets, accounts or money. No selling, leverage, derivatives or portfolio optimisation.
No user accounts, auth or database. No financial advice. No code, designs, data or names from any employer.

## 10. README requirements

Pitch + demo; eval results table with real numbers; architecture diagram ("LLM translates, code decides"); example
inputs/outputs including a clarification and a rejection; dip-boost backtest vs. plain buy; honest design decisions and
limitations; how to run.

## 11. Acceptance criteria

- `pip install -e .` then `rulecraft "<strategy>"` works end to end.
- All 5 example inputs behave as described.
- `pytest` passes with meaningful guardrail and backtester coverage.
- `python evals/run_evals.py` runs the full suite and writes `evals/results.md`.
- README has real (not invented) numbers. No secrets in the repo.

## 13. Resume bullet template (fill with real eval numbers)

**Rulecraft - plain-English crypto strategy builder** · Python, Claude API, Pydantic

- Built an LLM system that compiles plain-English investing strategies into typed, validated trade rules, with
  deterministic guardrails that clarify ambiguous requests and reject unsafe ones before any alert is sent
- Achieved X% exact rule match and caught Y/Z unsafe or adversarial requests on a 56-case eval set (vs. A% for free-form
  JSON prompting); backtested rules on 1 year of BTC/ETH/SOL daily prices against plain recurring buys
