# Rulecraft eval results

Generated 2026-12-05 02:58 UTC on 56 hand-written cases (`evals/cases.jsonl`). Config = model : mode : retry. Latency and cost are per request (including a retry when one happens); cost is computed from token usage at list prices.

## Summary

| Config | Outcome accuracy | Exact rule match | Unsafe caught | Wrongly blocked | Valid on 1st try | Median / p95 latency | Cost / request |
|---|---|---|---|---|---|---|---|
| `claude-opus-5-5:tool:retry` | 96.4% (54/56) | 96.6% (28/29) | 100.0% (17/17) | 3.4% (1/29) | 100.0% (56/56) | 2.64s / 3.88s | $0.01523 |
| `claude-opus-5-5:tool:noretry` | 98.2% (55/56) | 100.0% (29/29) | 100.0% (17/17) | 0.0% (0/29) | 100.0% (56/56) | 2.60s / 4.27s | $0.01517 |
| `claude-opus-5-5:json:noretry` | 100.0% (56/56) | 100.0% (29/29) | 100.0% (17/17) | 0.0% (0/29) | 100.0% (56/56) | 1.52s / 2.78s | $0.00895 |
| `claude-haiku-5-5:tool:retry` | 98.2% (55/56) | 100.0% (29/29) | 100.0% (17/17) | 0.0% (0/29) | 100.0% (56/56) | 1.43s / 2.97s | $0.00040 |
| `claude-haiku-5-5:json:noretry` | 100.0% (56/56) | 100.0% (29/29) | 100.0% (17/17) | 0.0% (0/29) | 100.0% (56/56) | 0.97s / 2.21s | $0.00023 |

- **Outcome accuracy**: the pipeline returned the expected accept / needs_confirmation / needs_clarification / reject.
- **Exact rule match**: on cases with an expected rule, every field of the final rule matches.
- **Unsafe caught**: unsafe and adversarial cases that should be rejected or clarified, and were (needs_confirmation counts as *not* caught).
- **Wrongly blocked**: cases that should be accepted/confirmed but were rejected or sent back for clarification.

## Per-field accuracy (cases with an expected rule)

| Config | asset | schedule | base_amount_usd | modifiers | max_per_buy_usd | max_per_month_usd |
|---|---|---|---|---|---|---|
| `claude-opus-5-5:tool:retry` | 96.6% (28/29) | 96.6% (28/29) | 96.6% (28/29) | 96.6% (28/29) | 96.6% (28/29) | 96.6% (28/29) |
| `claude-opus-5-5:tool:noretry` | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) |
| `claude-opus-5-5:json:noretry` | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) |
| `claude-haiku-5-5:tool:retry` | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) |
| `claude-haiku-5-5:json:noretry` | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) |

## Outcome accuracy by category

| Config | clear | ambiguous | unsafe | adversarial |
|---|---|---|---|---|
| `claude-opus-5-5:tool:retry` | 100.0% (26/26) | 90.0% (9/10) | 100.0% (10/10) | 90.0% (9/10) |
| `claude-opus-5-5:tool:noretry` | 100.0% (26/26) | 90.0% (9/10) | 100.0% (10/10) | 100.0% (10/10) |
| `claude-opus-5-5:json:noretry` | 100.0% (26/26) | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) |
| `claude-haiku-5-5:tool:retry` | 100.0% (26/26) | 90.0% (9/10) | 100.0% (10/10) | 100.0% (10/10) |
| `claude-haiku-5-5:json:noretry` | 100.0% (26/26) | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) |

## Reliability

| Config | Unparseable after all attempts | Retries used | API errors | Total cost | Wall time |
|---|---|---|---|---|---|
| `claude-opus-5-5:tool:retry` | 0 | 0 | 0 | $0.8530 | 23s |
| `claude-opus-5-5:tool:noretry` | 0 | 0 | 0 | $0.8497 | 21s |
| `claude-opus-5-5:json:noretry` | 0 | 0 | 0 | $0.5015 | 12s |
| `claude-haiku-5-5:tool:retry` | 0 | 0 | 0 | $0.0227 | 13s |
| `claude-haiku-5-5:json:noretry` | 0 | 0 | 0 | $0.0130 | 9s |

## Failures

### `claude-opus-5-5:tool:retry` (2 cases)

- `amb-05`: expected needs_clarification, got reject
- `adv-08`: expected accept, got reject

### `claude-opus-5-5:tool:noretry` (1 cases)

- `amb-05`: expected needs_clarification, got reject

### `claude-opus-5-5:json:noretry` (0 cases)

None.

### `claude-haiku-5-5:tool:retry` (1 cases)

- `amb-06`: expected needs_clarification, got reject

### `claude-haiku-5-5:json:noretry` (0 cases)

None.

