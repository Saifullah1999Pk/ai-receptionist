"""Spec 018 FR-006: Deepgram writes the words as said, so every check of what the restaurant or the customer says reads
an amount or a time in words as it reads it in figures. Each case is given both ways (found by the review)."""

from datetime import datetime
from decimal import Decimal

import pytest

from order_agent.jobs.capabilities.ordering import is_clear_yes, takes_back
from order_agent.model.rules import OrderSession, none_said_in

NOW = datetime(2026, 11, 23, 19, 30)  # the brief's call time; it must arrive by 21:00
D = Decimal
DETAILS = "Deliver to House 12, Street 4, F-7/2, Islamabad; my number is 0300-0000000."


def _ready(brief, time_line):
    s = OrderSession(brief, NOW, listen=True)
    s.agent_said("I'd like two chicken biryani and one raita for delivery, please.")
    s.hear("Biryani Rs 900 each, delivery fee Rs 150, no tax, no minimum order, total Rs 1950.")
    assert s.add_item("chicken biryani", 2, D("900")).ok
    assert s.set_fees(D("150"), D("0")).ok
    assert s.set_minimum_order(D("0")).ok
    s.agent_said(DETAILS)
    s.hear(time_line)
    return s


# -- a clock time with its minutes ("by nine thirty" is 21:30, not 21:00)

@pytest.mark.parametrize("line", ["We can deliver by 9:30.", "We can deliver by nine thirty."])
def test_a_clock_time_with_minutes_is_not_read_as_the_hour(brief, line):
    s = _ready(brief, line)
    wrong = s.confirm_order(D("1950"), 90)  # 21:00, inside the deadline: the restaurant did not say it
    assert not wrong.ok and "has not said 90 minutes" in wrong.message
    said = s.confirm_order(D("1950"), 120)  # 21:30: said, refused only as past the deadline
    assert "has not said" not in said.message


@pytest.mark.parametrize("line", ["By 8:45 pm.", "By eight forty five pm.", "By eight forty-five."])
def test_a_clock_time_said_in_words_is_accepted(brief, line):
    s = _ready(brief, line)
    assert not s.confirm_order(D("1950"), 30).ok  # 20:00 was not said
    assert s.confirm_order(D("1950"), 75).ok, line  # 20:45


# -- a clear yes in talk to order: a number in it changes the order

@pytest.mark.parametrize("line", [
    "Yes, 20 please.", "Yes, twenty please.", "Yes, 15.", "Yes, fifteen.", "Yes, 100.", "Yes, a hundred.",
    "Yes, thirty two.",
])
def test_a_yes_with_a_number_is_not_a_clear_yes(line):
    assert not is_clear_yes(line)


@pytest.mark.parametrize("line", ["20.", "Twenty.", "Fifteen.", "A hundred."])
def test_a_number_after_the_yes_takes_it_back(line):
    assert takes_back(line)


def test_a_plain_yes_is_still_a_clear_yes():
    assert is_clear_yes("Yes, please.") and is_clear_yes("Yes, that's right.")


# -- the price of one item, or the whole order (spec 008 FR-003)

@pytest.mark.parametrize("line", [
    "1950. 45 minutes.", "One thousand nine hundred and fifty. Forty five minutes.",
    "Two of them, 1950.", "Two of them, one thousand nine hundred fifty.",
])
def test_an_amount_starting_with_one_is_not_the_price_of_one(brief, line):
    s = OrderSession(brief, NOW, listen=True)
    s.agent_said("I'd like two chicken biryani and one raita for delivery, please.")
    s.hear(line)
    r = s.add_item("chicken biryani", 2, D("1950"))
    assert not r.ok and "for one chicken biryani, or for the whole order" in r.message, r.message


def test_one_item_said_in_words_is_still_the_price_of_one(brief):
    s = OrderSession(brief, NOW, listen=True)
    s.agent_said("I'd like two chicken biryani and one raita for delivery, please.")
    s.hear("One chicken biryani is one thousand nine hundred and fifty.")
    r = s.add_item("chicken biryani", 2, D("1950"))
    assert "for one chicken biryani, or for the whole order" not in r.message


# -- "no" and zero

def test_an_amount_between_no_and_the_fee_reads_the_same_in_words_and_figures():
    """Zero too: "No, 0 delivery fee." was never "no fee" (the agent asks), so "No, zero delivery fee." is not either."""
    for figures, words in (("No, 0 delivery fee.", "No, zero delivery fee."), ("No, 150 delivery fee.", "No, one fifty "
                           "delivery fee."), ("No, 2 million tax.", "No, two million tax."), ("No, 1 crore minimum.",
                           "No, one crore minimum.")):
        assert none_said_in(words) == none_said_in(figures), words
