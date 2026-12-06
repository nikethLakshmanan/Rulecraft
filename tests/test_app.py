"""Drive the Streamlit UI headlessly with a fake compiler (no API calls)."""

from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from rulecraft.compiler import CompileResult  # noqa: E402
from rulecraft.schema import DraftRule  # noqa: E402

APP = str(Path(__file__).resolve().parent.parent / "app.py")
VAGUE = {"asset": "ETH", "schedule": None, "base_amount_usd": None, "modifiers": [], "max_per_buy_usd": None,
         "max_per_month_usd": None, "issues": [{"kind": "vague_trigger", "detail": "when it's low"}]}
CLEAR = {**VAGUE, "schedule": {"frequency": "weekly", "day_of_week": 0, "days_of_month": None},
         "base_amount_usd": 40, "issues": []}


@pytest.fixture
def fake_compile(monkeypatch):
    seen = []

    def compile(self, text):
        seen.append(text)
        return CompileResult(draft=DraftRule.model_validate(CLEAR if "User's answer" in text else VAGUE), attempts=1)

    monkeypatch.setattr("rulecraft.compiler.Compiler.compile", compile)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    return seen


def test_clarify_answer_confirm_backtest(fake_compile):
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.text_area(key="strategy").set_value("Buy some ETH when it's low.").run()
    at.button[[b.label for b in at.button].index("Compile rule")].click().run()
    assert any("Needs clarification" in m.value for m in at.markdown)

    at.text_input[0].set_value("$40 every Monday")  # typed and submitted together, as in a browser
    at.button[[b.label for b in at.button].index("Send answer")].click().run()
    assert "User's answer: $40 every Monday" in fake_compile[-1]
    assert any("Accepted" in m.value for m in at.markdown)

    at.button[[b.label for b in at.button].index("Yes, that's what I meant")].click().run()
    assert any("Backtest" in s.value for s in at.subheader)
    assert not at.exception
