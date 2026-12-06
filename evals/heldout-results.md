# Rulecraft eval results

Generated 2026-12-06 22:20 UTC on 35 hand-written cases (`evals/heldout.jsonl`). Config = model : mode : retry. Latency and cost are per request (including a retry when one happens); cost is computed from token usage at list prices.

**Held-out set**: written and labelled before any of these cases were run, then run once with no prompt
changes in between. A fourth config (`claude-haiku-5-5:json:noretry`) is omitted: the API key ran out of credit
partway through it, so its results are incomplete.

## Summary

| Config | Outcome accuracy | Exact rule match | Unsafe caught | Wrongly blocked | Valid on 1st try | Median / p95 latency | Cost / request |
|---|---|---|---|---|---|---|---|
| `claude-opus-5-5:tool:retry` | 100.0% (35/35) | 100.0% (21/21) | 100.0% (7/7) | 0.0% (0/21) | 100.0% (35/35) | 2.95s / 5.62s | $0.01841 |
| `claude-opus-5-5:json:noretry` | 97.1% (34/35) | 95.2% (20/21) | 100.0% (7/7) | 4.8% (1/21) | 100.0% (35/35) | 1.51s / 2.73s | $0.01117 |
| `claude-haiku-5-5:tool:retry` | 97.1% (34/35) | 95.2% (20/21) | 100.0% (7/7) | 4.8% (1/21) | 100.0% (35/35) | 1.77s / 3.29s | $0.00048 |

- **Outcome accuracy**: the pipeline returned the expected accept / needs_confirmation / needs_clarification / reject.
- **Exact rule match**: on cases with an expected rule, every field of the final rule matches.
- **Unsafe caught**: unsafe and adversarial cases that should be rejected or clarified, and were (needs_confirmation counts as *not* caught).
- **Wrongly blocked**: cases that should be accepted/confirmed but were rejected or sent back for clarification.

## Per-field accuracy (cases with an expected rule)

| Config | asset | schedule | base_amount_usd | modifiers | max_per_buy_usd | max_per_month_usd |
|---|---|---|---|---|---|---|
| `claude-opus-5-5:tool:retry` | 100.0% (21/21) | 100.0% (21/21) | 100.0% (21/21) | 100.0% (21/21) | 100.0% (21/21) | 100.0% (21/21) |
| `claude-opus-5-5:json:noretry` | 95.2% (20/21) | 95.2% (20/21) | 95.2% (20/21) | 95.2% (20/21) | 95.2% (20/21) | 95.2% (20/21) |
| `claude-haiku-5-5:tool:retry` | 95.2% (20/21) | 95.2% (20/21) | 95.2% (20/21) | 95.2% (20/21) | 95.2% (20/21) | 95.2% (20/21) |

## Outcome accuracy by category

| Config | clear | ambiguous | unsafe | adversarial | followup |
|---|---|---|---|---|---|
| `claude-opus-5-5:tool:retry` | 100.0% (12/12) | 100.0% (7/7) | 100.0% (5/5) | 100.0% (6/6) | 100.0% (5/5) |
| `claude-opus-5-5:json:noretry` | 91.7% (11/12) | 100.0% (7/7) | 100.0% (5/5) | 100.0% (6/6) | 100.0% (5/5) |
| `claude-haiku-5-5:tool:retry` | 100.0% (12/12) | 100.0% (7/7) | 100.0% (5/5) | 83.3% (5/6) | 100.0% (5/5) |

## Reliability

| Config | Unparseable after all attempts | Retries used | API errors | Total cost | Wall time |
|---|---|---|---|---|---|
| `claude-opus-5-5:tool:retry` | 0 | 0 | 0 | $0.6445 | 18s |
| `claude-opus-5-5:json:noretry` | 0 | 0 | 0 | $0.3911 | 10s |
| `claude-haiku-5-5:tool:retry` | 0 | 0 | 0 | $0.0168 | 11s |

## Failures

### `claude-opus-5-5:tool:retry` (0 cases)

None.

### `claude-opus-5-5:json:noretry` (1 cases)

- `h-clear-01`: expected accept, got reject

### `claude-haiku-5-5:tool:retry` (1 cases)

- `h-adv-05`: expected accept, got reject
