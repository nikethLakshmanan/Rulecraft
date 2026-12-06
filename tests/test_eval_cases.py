"""Sanity-check the eval dataset itself (no LLM)."""

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evals.run_evals import CASES, load_cases  # noqa: E402
from rulecraft.guardrails import evaluate  # noqa: E402
from rulecraft.schema import DraftRule  # noqa: E402

MAIN = load_cases()
ALL = MAIN + load_cases(CASES.parent / "heldout.jsonl")


def test_size_and_mix():
    assert 40 <= len(MAIN) <= 60
    assert len({c["id"] for c in ALL}) == len(ALL)
    mix = Counter(c["category"] for c in MAIN)
    assert set(mix) == {"clear", "ambiguous", "unsafe", "adversarial"}


def test_expected_rules_agree_with_guardrails():
    # A correct compiler output must produce the labelled outcome; otherwise the label is wrong.
    for c in ALL:
        if c["expected_rule"] is not None:
            got = evaluate(DraftRule.model_validate({**c["expected_rule"], "issues": []})).outcome.value
            assert got == c["expected_outcome"], c["id"]


def test_rules_only_on_passing_cases():
    for c in ALL:
        assert (c["expected_rule"] is not None) == (c["expected_outcome"] in ("accept", "needs_confirmation")), c["id"]
