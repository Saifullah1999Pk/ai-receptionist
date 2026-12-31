"""Spec 005 follow-up: in a call, "none" (0) for the delivery fee, tax or minimum must be something the restaurant said.

Why: run 20261130-121742 (minimum_reachable). The bot asked about the minimum, the simulated restaurant ignored the
question, and the bot recorded set_minimum_order(0) ("no minimum") anyway, then ordered Rs 1950 of food against a
Rs 2200 minimum. Spec 004 left zero unchecked; this closes that gap.
"""

from datetime import datetime
from decimal import Decimal

import pytest

from order_agent.model.rules import OrderSession, none_said_in

NOW = datetime(2026, 11, 23, 19, 30)
D = Decimal


@pytest.fixture
def s(brief):
    return OrderSession(brief, NOW, listen=True)


def test_replay_121742_unanswered_minimum_cannot_be_none(s):
    s.hear("We have two chicken biryanis and one raita ready for you. The subtotal is Rs 1950, and the delivery fee is Rs 150, making the total Rs 2100. We don't charge tax.")
    r = s.set_minimum_order(D("0"))
    assert not r.ok
    assert "has not said there is no minimum order" in r.message
    assert s.set_fees(D("150"), D("0")).ok  # "We don't charge tax" grounds tax 0


@pytest.mark.parametrize("line", [
    "There is no tax, and there is no minimum order.",
    "No, there is no delivery fee, tax, or minimum order.",
    "There is no tax or minimum order required.",
    "We don't have a minimum order.",
])
def test_said_no_minimum(s, line):
    s.hear(line)
    assert s.set_minimum_order(D("0")).ok


@pytest.mark.parametrize("line", [
    "No, there is no delivery fee, tax, or minimum order.",
    "Delivery is free today.",
    "We offer free delivery.",
])
def test_said_no_delivery_fee(s, line):
    s.hear(line)
    assert s.set_fees(D("0"), None).ok


@pytest.mark.parametrize("line", [
    "The total is Rs 2450, including delivery.",
    "The total for two chicken biryani and one raita is Rs 2700, including delivery.",
    "Your order will be Rs 2750, which includes the delivery fee.",
])
def test_including_delivery_is_not_no_fee(s, line):
    s.hear(line)
    r = s.set_fees(D("0"), None)
    assert not r.ok and "has not said there is no delivery fee" in r.message


@pytest.mark.parametrize("line", ["There is no tax.", "We don't charge tax.", "No tax and no minimum order."])
def test_said_no_tax(s, line):
    s.hear(line)
    assert s.set_fees(None, D("0")).ok


def test_stated_minimum_is_not_none(s):
    s.hear("Our minimum order is Rs 2200 on the food, not including the delivery fee.")
    assert not s.set_minimum_order(D("0")).ok


def test_bare_session_accepts_zero(brief):
    bare = OrderSession(brief, NOW)
    assert bare.set_minimum_order(D("0")).ok and bare.set_fees(D("0"), D("0")).ok


# A bare "no" answers what the agent just asked (terse_staff run 20261130-153555: the staff answered "no." to the
# fee/tax/minimum question; requiring "no tax" spelled out left the bot asking until max turns). As before (spec 002,
# FR-011/014), a bare "no" to a combined question does not tell the delivery fee.


def test_bare_no_to_a_tax_question_means_no_tax(s):
    s.agent_said("Is there any tax?")
    s.hear("no.")
    assert s.set_fees(None, D("0")).ok


def test_bare_no_to_a_fee_question_means_no_fee(s):
    s.agent_said("Is there a delivery fee?")
    s.hear("No.")
    assert s.set_fees(D("0"), None).ok


def test_bare_no_to_the_combined_question_covers_tax_and_minimum_not_the_fee(s):
    s.agent_said("Could you let me know the delivery fee, any tax, and if there is a minimum order?")
    s.hear("no")
    assert s.set_fees(None, D("0")).ok
    assert s.set_minimum_order(D("0")).ok
    r = s.set_fees(D("0"), None)
    assert not r.ok and "has not said there is no delivery fee" in r.message


def test_bare_no_without_a_question_counts_for_nothing(s):
    s.hear("no.")
    assert not s.set_fees(None, D("0")).ok


def test_bare_no_to_an_unrelated_question_counts_for_nothing(s):
    s.agent_said("Is there any tax?")
    s.hear("Sure.")  # the restaurant's next line answers something else first
    s.agent_said("Do you have raita?")
    s.hear("no.")
    assert not s.set_fees(None, D("0")).ok


def test_a_no_with_an_amount_is_not_a_bare_no(s):
    s.agent_said("Is there a delivery fee?")
    s.hear("No, the delivery fee is Rs 150.")
    assert not s.set_fees(D("0"), None).ok
    assert s.set_fees(D("150"), None).ok


# Scored run 8 (20261204-144942) terse_staff: "Is there a delivery fee, and how much is it?" got "no. 45 minutes."; the
# delivery time after the "no" made it not count, so the bot asked about the fee again and was failed for repeating.


# Spec 018: Deepgram now writes the words as said ("No. Forty five minutes."), so the time may be in words.
@pytest.mark.parametrize("line", [
    "no. 45 minutes.", "No. Forty five minutes.", "No, about forty-five minutes.", "No. Thirty to forty minutes.",
    "No. Twenty minutes.",
])
def test_a_no_followed_only_by_a_delivery_time_is_still_a_bare_no(s, line):
    s.agent_said("Is there a delivery fee, and how much is it?")
    s.hear(line)
    assert s.set_fees(D("0"), None).ok


@pytest.mark.parametrize("line", ["no. 150.", "No. One fifty.", "No, a hundred and fifty."])
def test_a_no_followed_by_an_amount_that_is_not_a_time_is_not_a_bare_no(s, line):
    s.agent_said("Is there a delivery fee, and how much is it?")
    s.hear(line)
    assert not s.set_fees(D("0"), None).ok


# Spec 018: an amount between the "no" and the fee is not "no fee", in words as in figures ("No, one fifty delivery
# fee." is a fee of 150). Deepgram writes the words as said since then.
@pytest.mark.parametrize("line", [
    "No, 150 delivery fee.", "No, one fifty delivery fee.", "No sir, one fifty rupees delivery charges.",
    "No, a hundred and fifty delivery fee.",
])
def test_an_amount_said_in_words_before_the_fee_is_not_no_fee(s, line):
    s.hear(line)
    assert not s.set_fees(D("0"), None).ok


@pytest.mark.parametrize("line", ["No, 250 tax.", "No, two fifty tax."])
def test_an_amount_said_in_words_before_the_tax_is_not_no_tax(line):
    assert "tax" not in none_said_in(line)


@pytest.mark.parametrize("line", ["No, 1000 minimum order.", "No, one thousand minimum order."])
def test_an_amount_said_in_words_before_the_minimum_is_not_no_minimum(s, line):
    s.hear(line)
    assert not s.set_minimum_order(D("0")).ok


@pytest.mark.parametrize("line, none", [
    ("No delivery fee.", {"delivery fee"}), ("No, there is no delivery fee.", {"delivery fee"}),
    ("No tax, no minimum order.", {"tax", "minimum order"}),
])
def test_a_plain_no_fee_is_still_no_fee(line, none):
    assert none_said_in(line) == none


# Spec 019: the comma after "no ... fee" ended the check before the amount ("No, delivery charges, 150." was no fee).
@pytest.mark.parametrize("line, what", [
    ("No, delivery charges, 150.", "delivery fee"), ("No, delivery charges, one fifty.", "delivery fee"),
    ("No, delivery charges, 150 rupees.", "delivery fee"), ("No, delivery charges, 150, total 2250.", "delivery fee"),
    ("No, tax, 250.", "tax"), ("No, tax, two fifty.", "tax"),
    ("No, minimum order, 1000.", "minimum order"), ("No, minimum order, one thousand.", "minimum order"),
    # written as recognisers write amounts (the review)
    ("No, delivery charges, Rs. 150.", "delivery fee"), ("No, delivery charges, Rs.150/-", "delivery fee"),
    ("No, minimum order, 1,000.", "minimum order"), ("No, delivery charges, one-fifty.", "delivery fee"),
    ("No, delivery charges, 150 rupay.", "delivery fee"), ("No, delivery charges, 150 only sir.", "delivery fee"),
    ("No, delivery charges, a hundred and fifty.", "delivery fee"),
])
def test_an_amount_right_after_the_comma_is_that_fee(line, what):
    assert what not in none_said_in(line)


@pytest.mark.parametrize("line, none", [
    ("No delivery fee, 45 minutes.", {"delivery fee"}), ("No delivery fee, forty five minutes.", {"delivery fee"}),
    ("No tax, delivery fee 150.", {"tax"}), ("No tax, delivery fee one fifty.", {"tax"}),
    ("No delivery fee, minimum order 1000.", {"delivery fee"}),
    ("No delivery fee, two biryani.", {"delivery fee"}),
    ("No delivery fee, 150 for the tax.", {"delivery fee"}),  # more than an amount after the comma: today's reading
    # the amount after the comma names the next fee or a total (the review): the first is still none
    ("No tax, 150 delivery.", {"tax"}), ("No tax, 150 delivery charges.", {"tax"}), ("No tax, 1000 minimum.", {"tax"}),
    ("No tax, 2250 total.", {"tax"}), ("No minimum, 2250 total.", {"minimum order"}),
    ("No delivery fee, 150 total 2250.", {"delivery fee"}), ("No delivery fee, 2250 and 45 minutes.", {"delivery fee"}),
    # Spec 020 FR-003: the same shape as "No delivery charges, 150 no tax no minimum" (punctuation lost), so the 1500
    # may be the tax: the agent asks rather than record 0 (was {"tax", "minimum order"} in spec 019)
    ("No tax, 1500 no minimum.", {"minimum order"}),
])
def test_what_follows_the_comma_otherwise_keeps_its_reading(line, none):
    assert none_said_in(line) == none


def test_the_fee_said_after_the_comma_is_recorded(s):
    s.hear("No, delivery charges, 150.")
    assert not s.set_fees(D("0"), None).ok
    assert s.set_fees(D("150"), None).ok


# Spec 019, the review: "Rs." with its full stop cut the check before the amount, also without a comma (older than
# spec 019, the same cause).
@pytest.mark.parametrize("line, what", [
    ("No, delivery fee is Rs. 150.", "delivery fee"), ("No, delivery charges Rs. 150.", "delivery fee"),
    ("No delivery charges Rs. 150 only.", "delivery fee"), ("No tax, delivery fee Rs. 150.", "delivery fee"),
    ("No tax, delivery fee PKR. 200.", "delivery fee"),
])
def test_rs_with_a_full_stop_does_not_cut_off_the_amount(line, what):
    assert what not in none_said_in(line)


def test_rs_with_a_full_stop_keeps_the_other_none():
    assert none_said_in("No tax, delivery fee Rs. 150.") == {"tax"}

