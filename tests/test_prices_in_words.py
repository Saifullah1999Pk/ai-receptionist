"""Spec 018: Deepgram writes the words as said. The restaurant's lines of the scripted call 2026-12-31 (call A, after
the change), as Deepgram heard them, ground the fees, the minimum and the plan, as the same lines in figures do.

These pass before and after spec 018: they show the checks read the words, so asking Deepgram for words is safe."""

from datetime import datetime
from decimal import Decimal

import pytest

from order_agent.model.planning import PlanLine
from order_agent.model.rules import OrderSession

NOW = datetime(2026, 12, 10, 19, 30)
IN_WORDS = (
    "For spicy dishes, we have chicken karahi, half for fourteen fifty, and chicken tikka for six hundred and fifty. "
    "Naan is sixty.",
    "Delivery fee is one hundred and fifty rupees. Tax is two hundred and fifty, and the minimum order is one thousand.",
)
IN_FIGURES = (
    "For spicy dishes, we have chicken karahi, half for 1450, and chicken tikka for 650. Naan is 60.",
    "Delivery fee is 150 rupees. Tax is 250, and the minimum order is 1,000.",
)


@pytest.mark.parametrize("lines", [IN_WORDS, IN_FIGURES], ids=["words", "figures"])
def test_prices_said_in_words_ground_the_fees_the_minimum_and_the_plan(make_brief, lines):
    s = OrderSession(make_brief(wanted=[], goal="spicy dinner for two", budget_pkr=Decimal("3000")), NOW, listen=True)
    s.agent_said("What do you have that is spicy, and what are the prices, delivery fee, tax and minimum order?")
    for line in lines:
        s.hear(line)
    assert s.set_fees(Decimal("150"), Decimal("250")).ok
    assert s.set_minimum_order(Decimal("1000")).ok
    result = s.plan_order([PlanLine("chicken karahi", 1, Decimal("1450")), PlanLine("chicken tikka", 1, Decimal("650"))])
    assert result.ok, result.message


@pytest.mark.parametrize("line", ["Fine. Delivery is one fifty.", "Fine. Delivery is 150."])
def test_a_fee_said_in_words_is_the_fee(brief, line):
    s = OrderSession(brief, NOW, listen=True)
    s.agent_said("Is there a delivery fee?")
    s.hear(line)
    assert s.set_fees(Decimal("150"), None).ok


def test_the_figures_deepgram_wrote_before_spec_018_did_not_ground_the_fee(brief):
    """Why the change: "one fifty" formatted as "1 50" is two numbers to the price checks."""
    s = OrderSession(brief, NOW, listen=True)
    s.agent_said("Is there a delivery fee?")
    s.hear("Fine. Delivery is 1 50.")
    assert not s.set_fees(Decimal("150"), None).ok
