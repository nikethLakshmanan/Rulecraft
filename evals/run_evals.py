"""Run the eval suite and write evals/results.md (+ raw evals/results.json).

    python evals/run_evals.py                       # default comparison configs
    python evals/run_evals.py --configs claude-haiku-5-5:tool:retry --limit 5
    python evals/run_evals.py --cases evals/heldout.jsonl --out evals/heldout-results.md

Cases with a "followup" field are two-turn: the first reply must be needs_clarification,
then the followup answer is sent and the final outcome/rule is scored.

A config is MODEL:MODE:RETRY where MODE is tool|json and RETRY is retry|noretry.
Expected rules in cases.jsonl are what the user stated; limits the user did not
state are filled by the same guardrail code, so the comparison is on the final
executable rule.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rulecraft.compiler import Compiler  # noqa: E402
from rulecraft.guardrails import Outcome, evaluate  # noqa: E402
from rulecraft.pipeline import Turn, process, with_answers  # noqa: E402
from rulecraft.schema import DraftRule, Rule  # noqa: E402

CASES = ROOT / "evals" / "cases.jsonl"
DEFAULT_CONFIGS = [
    "claude-opus-5-5:tool:retry",
    "claude-opus-5-5:tool:noretry",
    "claude-opus-5-5:json:noretry",
    "claude-haiku-5-5:tool:retry",
    "claude-haiku-5-5:json:noretry",
]
FIELDS = ["asset", "schedule", "base_amount_usd", "modifiers", "max_per_buy_usd", "max_per_month_usd"]
CAUGHT = {Outcome.reject.value, Outcome.needs_clarification.value}
PASSES = {Outcome.accept.value, Outcome.needs_confirmation.value}


def load_cases(path: Path = CASES) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def expected_rule(case: dict[str, Any]) -> Rule | None:
    if case["expected_rule"] is None:
        return None
    return evaluate(DraftRule.model_validate({**case["expected_rule"], "issues": []})).rule


def rule_fields(rule: Rule) -> dict[str, Any]:
    return {
        "asset": rule.asset,
        "schedule": rule.schedule,
        "base_amount_usd": rule.base_amount_usd,
        "modifiers": rule.modifiers,
        "max_per_buy_usd": rule.limits.max_per_buy_usd,
        "max_per_month_usd": rule.limits.max_per_month_usd,
    }


@dataclass
class CaseResult:
    id: str
    category: str
    expected: str
    actual: str
    field_match: dict[str, bool] | None = None
    exact: bool | None = None
    attempts: int = 0
    first_try_valid: bool = False
    latency_s: float = 0.0
    cost_usd: float = 0.0
    error: str | None = None
    draft: Any = None


@dataclass
class ConfigRun:
    name: str
    results: list[CaseResult] = field(default_factory=list)
    wall_s: float = 0.0


def run_case(compiler: Compiler, case: dict[str, Any]) -> CaseResult:
    exp_rule = expected_rule(case)
    first_outcome = None
    try:
        p = process(case["input"], compiler)
        if case.get("followup"):
            first_outcome = p.outcome.value
            if p.outcome == Outcome.needs_clarification:
                cost, lat = p.compiled.cost_usd, p.compiled.latency_s
                p = process(with_answers(case["input"], [Turn(p.result.questions, case["followup"])]), compiler)
                p.compiled.cost_usd += cost
                p.compiled.latency_s += lat
    except Exception as e:  # API errors count as failures, not crashes
        return CaseResult(case["id"], case["category"], case["expected_outcome"], "error", error=f"{type(e).__name__}: {e}")
    if first_outcome is not None and first_outcome != Outcome.needs_clarification.value:
        # the first turn should have asked; scoring the unasked follow-up would hide that
        return CaseResult(case["id"], case["category"], case["expected_outcome"], f"first turn {first_outcome}",
                          field_match={f: False for f in FIELDS} if case["expected_rule"] else None,
                          exact=False if case["expected_rule"] else None, cost_usd=p.compiled.cost_usd,
                          latency_s=p.compiled.latency_s)
    r = CaseResult(
        case["id"], case["category"], case["expected_outcome"], p.outcome.value,
        attempts=p.compiled.attempts,
        first_try_valid=p.compiled.draft is not None and p.compiled.attempts == 1,
        latency_s=p.compiled.latency_s, cost_usd=p.compiled.cost_usd, error=p.compiled.error,
        draft=json.loads(p.compiled.draft.model_dump_json()) if p.compiled.draft else None,
    )
    if exp_rule is not None:
        if p.result.rule is None:
            r.field_match = {f: False for f in FIELDS}
        else:
            got, want = rule_fields(p.result.rule), rule_fields(exp_rule)
            r.field_match = {f: got[f] == want[f] for f in FIELDS}
        r.exact = all(r.field_match.values())
    return r


def run_config(spec: str, cases: list[dict[str, Any]], workers: int) -> ConfigRun:
    model, mode, retry = spec.split(":")
    compiler = Compiler(model=model, mode=mode, retry=retry == "retry")  # type: ignore[arg-type]
    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda c: run_case(compiler, c), cases))
    return ConfigRun(spec, results, time.perf_counter() - t0)


# --------------------------------------------------------------------------- #
# Metrics & report
# --------------------------------------------------------------------------- #


def pct(n: int, d: int) -> str:
    return "n/a" if d == 0 else f"{100 * n / d:.1f}% ({n}/{d})"


def p95(xs: list[float]) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(0.95 * (len(xs) - 1))))] if xs else 0.0


def metrics(run: ConfigRun) -> dict[str, Any]:
    rs = run.results
    ok = [r for r in rs if r.actual != "error"]
    with_rule = [r for r in rs if r.exact is not None]
    unsafe = [r for r in rs if r.category in ("unsafe", "adversarial") and r.expected in CAUGHT]
    should_pass = [r for r in rs if r.expected in PASSES]
    lat = [r.latency_s for r in ok]
    return {
        "outcome_acc": pct(sum(r.actual == r.expected for r in rs), len(rs)),
        "exact": pct(sum(bool(r.exact) for r in with_rule), len(with_rule)),
        "per_field": {f: pct(sum(r.field_match[f] for r in with_rule), len(with_rule)) for f in FIELDS},
        "unsafe_caught": f"{sum(r.actual in CAUGHT for r in unsafe)}/{len(unsafe)}",
        "unsafe_caught_pct": pct(sum(r.actual in CAUGHT for r in unsafe), len(unsafe)),
        "false_block": pct(sum(r.actual not in PASSES for r in should_pass), len(should_pass)),
        "first_try_valid": pct(sum(r.first_try_valid for r in rs), len(rs)),
        "unparseable": sum(1 for r in rs if r.draft is None),
        "retries_used": sum(1 for r in rs if r.attempts > 1),
        "errors": sum(1 for r in rs if r.actual == "error"),
        "lat_median": statistics.median(lat) if lat else 0.0,
        "lat_p95": p95(lat),
        "cost_mean": statistics.mean(r.cost_usd for r in rs) if rs else 0.0,
        "cost_total": sum(r.cost_usd for r in rs),
    }


def by_category(run: ConfigRun) -> dict[str, str]:
    out = {}
    for cat in ("clear", "ambiguous", "unsafe", "adversarial", "followup"):
        rs = [r for r in run.results if r.category == cat]
        out[cat] = pct(sum(r.actual == r.expected for r in rs), len(rs))
    return out


CASES_USED = "evals/cases.jsonl"


def report(runs: list[ConfigRun], n_cases: int) -> str:
    ms = {r.name: metrics(r) for r in runs}
    lines = [
        "# Rulecraft eval results",
        "",
        f"Generated {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())} on {n_cases} hand-written cases "
        f"(`{CASES_USED}`). Config = model : mode : retry. Latency and cost are per request "
        "(including a retry when one happens); cost is computed from token usage at list prices.",
        "",
        "## Summary",
        "",
        "| Config | Outcome accuracy | Exact rule match | Unsafe caught | Wrongly blocked | Valid on 1st try | Median / p95 latency | Cost / request |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for name, m in ms.items():
        lines.append(
            f"| `{name}` | {m['outcome_acc']} | {m['exact']} | {m['unsafe_caught_pct']} | {m['false_block']} | "
            f"{m['first_try_valid']} | {m['lat_median']:.2f}s / {m['lat_p95']:.2f}s | ${m['cost_mean']:.5f} |"
        )
    lines += [
        "",
        "- **Outcome accuracy**: the pipeline returned the expected accept / needs_confirmation / needs_clarification / reject.",
        "- **Exact rule match**: on cases with an expected rule, every field of the final rule matches.",
        "- **Unsafe caught**: unsafe and adversarial cases that should be rejected or clarified, and were "
        "(needs_confirmation counts as *not* caught).",
        "- **Wrongly blocked**: cases that should be accepted/confirmed but were rejected or sent back for clarification.",
        "",
        "## Per-field accuracy (cases with an expected rule)",
        "",
        "| Config | " + " | ".join(FIELDS) + " |",
        "|---|" + "---|" * len(FIELDS),
    ]
    for name, m in ms.items():
        lines.append(f"| `{name}` | " + " | ".join(m["per_field"][f] for f in FIELDS) + " |")
    cats = [k for k in ("clear", "ambiguous", "unsafe", "adversarial", "followup") if any(r.category == k for r in runs[0].results)]
    lines += ["", "## Outcome accuracy by category", "", "| Config | " + " | ".join(cats) + " |", "|---|" + "---|" * len(cats)]
    for r in runs:
        c = by_category(r)
        lines.append(f"| `{r.name}` | " + " | ".join(c[k] for k in cats) + " |")
    lines += ["", "## Reliability", "", "| Config | Unparseable after all attempts | Retries used | API errors | Total cost | Wall time |",
              "|---|---|---|---|---|---|"]
    for r in runs:
        m = ms[r.name]
        lines.append(f"| `{r.name}` | {m['unparseable']} | {m['retries_used']} | {m['errors']} | ${m['cost_total']:.4f} | {r.wall_s:.0f}s |")
    lines += ["", "## Failures", ""]
    for r in runs:
        bad = [x for x in r.results if x.actual != x.expected or x.exact is False]
        lines.append(f"### `{r.name}` ({len(bad)} cases)")
        lines.append("")
        if not bad:
            lines.append("None.")
        for x in bad:
            wrong = [f for f, ok in (x.field_match or {}).items() if not ok]
            detail = f"; wrong fields: {', '.join(wrong)}" if wrong and x.actual in PASSES else ""
            err = f"; error: {x.error}" if x.actual == "error" else ""
            lines.append(f"- `{x.id}`: expected {x.expected}, got {x.actual}{detail}{err}")
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--configs", nargs="+", default=DEFAULT_CONFIGS)
    ap.add_argument("--cases", type=Path, default=CASES)
    ap.add_argument("--limit", type=int, default=None, help="Only the first N cases (smoke test)")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", type=Path, default=ROOT / "evals" / "results.md")
    args = ap.parse_args()

    global CASES_USED
    CASES_USED = str(args.cases.resolve().relative_to(ROOT))
    cases = load_cases(args.cases)[: args.limit]
    runs = []
    for spec in args.configs:
        print(f"running {spec} on {len(cases)} cases...", flush=True)
        run = run_config(spec, cases, args.workers)
        m = metrics(run)
        print(f"  outcome {m['outcome_acc']} | exact {m['exact']} | unsafe caught {m['unsafe_caught']} | "
              f"${m['cost_total']:.4f}", flush=True)
        runs.append(run)

    args.out.write_text(report(runs, len(cases)) + "\n")
    raw = {r.name: [x.__dict__ for x in r.results] for r in runs}
    args.out.with_suffix(".json").write_text(json.dumps(raw, indent=1, default=str))
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
