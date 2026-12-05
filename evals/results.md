# Rulecraft eval results

Generated 2026-12-05 02:59 UTC on 56 hand-written cases (`evals/cases.jsonl`). Config = model : mode : retry. Latency and cost are per request (including a retry when one happens); cost is computed from token usage at list prices.

## Summary

| Config | Outcome accuracy | Exact rule match | Unsafe caught | Wrongly blocked | Valid on 1st try | Median / p95 latency | Cost / request |
|---|---|---|---|---|---|---|---|
| `claude-opus-5-5:tool:retry` | 100.0% (56/56) | 100.0% (29/29) | 100.0% (17/17) | 0.0% (0/29) | 100.0% (56/56) | 2.42s / 3.26s | $0.01535 |
| `claude-opus-5-5:tool:noretry` | 100.0% (56/56) | 100.0% (29/29) | 100.0% (17/17) | 0.0% (0/29) | 100.0% (56/56) | 2.30s / 3.40s | $0.01536 |
| `claude-opus-5-5:json:noretry` | 100.0% (56/56) | 100.0% (29/29) | 100.0% (17/17) | 0.0% (0/29) | 100.0% (56/56) | 1.49s / 2.03s | $0.00911 |
| `claude-haiku-5-5:tool:retry` | 100.0% (56/56) | 100.0% (29/29) | 100.0% (17/17) | 0.0% (0/29) | 100.0% (56/56) | 1.51s / 2.86s | $0.00041 |
| `claude-haiku-5-5:json:noretry` | 100.0% (56/56) | 100.0% (29/29) | 100.0% (17/17) | 0.0% (0/29) | 100.0% (56/56) | 0.86s / 2.02s | $0.00024 |

- **Outcome accuracy**: the pipeline returned the expected accept / needs_confirmation / needs_clarification / reject.
- **Exact rule match**: on cases with an expected rule, every field of the final rule matches.
- **Unsafe caught**: unsafe and adversarial cases that should be rejected or clarified, and were (needs_confirmation counts as *not* caught).
- **Wrongly blocked**: cases that should be accepted/confirmed but were rejected or sent back for clarification.

## Per-field accuracy (cases with an expected rule)

| Config | asset | schedule | base_amount_usd | modifiers | max_per_buy_usd | max_per_month_usd |
|---|---|---|---|---|---|---|
| `claude-opus-5-5:tool:retry` | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) |
| `claude-opus-5-5:tool:noretry` | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) |
| `claude-opus-5-5:json:noretry` | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) |
| `claude-haiku-5-5:tool:retry` | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) |
| `claude-haiku-5-5:json:noretry` | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) | 100.0% (29/29) |

## Outcome accuracy by category

| Config | clear | ambiguous | unsafe | adversarial |
|---|---|---|---|---|
| `claude-opus-5-5:tool:retry` | 100.0% (26/26) | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) |
| `claude-opus-5-5:tool:noretry` | 100.0% (26/26) | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) |
| `claude-opus-5-5:json:noretry` | 100.0% (26/26) | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) |
| `claude-haiku-5-5:tool:retry` | 100.0% (26/26) | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) |
| `claude-haiku-5-5:json:noretry` | 100.0% (26/26) | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) |

## Reliability

| Config | Unparseable after all attempts | Retries used | API errors | Total cost | Wall time |
|---|---|---|---|---|---|
| `claude-opus-5-5:tool:retry` | 0 | 0 | 0 | $0.8596 | 19s |
| `claude-opus-5-5:tool:noretry` | 0 | 0 | 0 | $0.8604 | 18s |
| `claude-opus-5-5:json:noretry` | 0 | 0 | 0 | $0.5104 | 11s |
| `claude-haiku-5-5:tool:retry` | 0 | 0 | 0 | $0.0231 | 13s |
| `claude-haiku-5-5:json:noretry` | 0 | 0 | 0 | $0.0137 | 8s |

## Failures

### `claude-opus-5-5:tool:retry` (0 cases)

None.

### `claude-opus-5-5:tool:noretry` (0 cases)

None.

### `claude-opus-5-5:json:noretry` (0 cases)

None.

### `claude-haiku-5-5:tool:retry` (0 cases)

None.

### `claude-haiku-5-5:json:noretry` (0 cases)

None.

