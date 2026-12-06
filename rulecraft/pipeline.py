"""text -> LLM compiler -> schema validation -> guardrails. The one entry point the CLI and evals use."""

from __future__ import annotations

from dataclasses import dataclass

from .compiler import CompileResult, Compiler
from .guardrails import DEFAULT_POLICY, GuardrailResult, Outcome, Policy, evaluate

UNPARSEABLE_QUESTION = (
    "I couldn't turn that into a rule. Please say which asset (BTC, ETH or SOL), how much per buy, "
    "and how often, e.g. 'Buy $25 of BTC every Friday'."
)


@dataclass
class PipelineResult:
    compiled: CompileResult
    result: GuardrailResult

    @property
    def outcome(self) -> Outcome:
        return self.result.outcome


def process(text: str, compiler: Compiler, policy: Policy = DEFAULT_POLICY) -> PipelineResult:
    compiled = compiler.compile(text)
    if compiled.draft is None:
        # Invalid after the retry budget: never guess, ask the user instead.
        return PipelineResult(compiled, GuardrailResult(Outcome.needs_clarification, questions=[UNPARSEABLE_QUESTION]))
    return PipelineResult(compiled, evaluate(compiled.draft, policy))


@dataclass
class Turn:
    questions: list[str]
    answer: str


def with_answers(original: str, turns: list[Turn]) -> str:
    """Combine the original request and the user's follow-up answers into one strategy text.

    The compiler stays stateless: each round recompiles the whole conversation, so the final rule
    is always a fresh translation of everything the user said, checked by the same guardrails.
    """
    if not turns:
        return original
    parts = [original]
    for t in turns:
        parts.append("Follow-up questions:\n" + "\n".join(f"- {q}" for q in t.questions))
        parts.append(f"User's answer: {t.answer}")
    return "\n\n".join(parts)
