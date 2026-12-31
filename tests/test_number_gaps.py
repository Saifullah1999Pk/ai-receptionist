"""Spec 020: the number gaps specs 018 and 019 and their reviews left, each line read as meant."""

from datetime import datetime
from decimal import Decimal

import pytest

from order_agent.jobs.capabilities.ordering import is_clear_yes
from order_agent.model.rules import OrderSession, none_said_in
from order_agent.model.spoken_numbers import amounts_in

NOW = datetime(2026, 11, 23, 19, 30)  # the brief's call time; it must arrive by 21:00
D = Decimal
DETAILS = "Deliver to House 12, Street 4, F-7/2, Islamabad; my number is 0300-0000000."
ORDER = "I'd like two chicken biryani and one raita for delivery, please."


# -- User Story 1: a fee said is never "no fee"

@pytest.mark.parametrize("line", [
    "No delivery fee, it's 150.", "No delivery fee, it is 150.", "No delivery fee, that's 150.",
    "No delivery fee, it's one fifty.", "No, delivery charges, 1,50,000.",
])
def test_an_amount_said_after_the_comma_is_the_fee(line):
    assert "delivery fee" not in none_said_in(line)


def test_with_the_punctuation_lost_the_amount_after_the_comma_is_the_first_fee():
    assert none_said_in("No delivery charges, 150 no tax no minimum") == {"tax", "minimum order"}
    assert none_said_in("No delivery charges, one fifty no tax no minimum") == {"tax", "minimum order"}


def test_an_unclear_amount_before_another_no_makes_the_agent_ask():
    """FR-003: "No tax, 1500 no minimum." cannot be told apart from the line above: tax is not recorded as 0."""
    assert none_said_in("No tax, 1500 no minimum.") == {"minimum order"}


@pytest.mark.parametrize("line", ["No delivery fee, it's 45 minutes.", "No delivery fee, it's free."])
def test_what_is_not_an_amount_keeps_no_fee(line):
    assert none_said_in(line) == {"delivery fee"}


# -- User Story 2: prices and times read as meant

@pytest.mark.parametrize("text, amount", [
    ("1,50,000", 150000), ("Rs 2,50,000", 250000), ("12,50,000", 1250000), ("1,000", 1000), ("2,50,000 rupees", 250000),
])
def test_pakistani_grouping_is_one_number(text, amount):
    assert D(amount) in amounts_in(text)


@pytest.mark.parametrize("text, amount", [
    ("one and a half thousand", 1500), ("two and a half lakh", 250000), ("2 and a half thousand", 2500),
    ("twenty five and a half thousand", 25500),
])
def test_and_a_half_before_a_large_number_is_read(text, amount):
    assert D(amount) in amounts_in(text)


def test_and_a_half_alone_is_not_a_new_amount():
    assert amounts_in("one and a half") == {D(1)} and amounts_in("an hour and a half") == set()


def test_a_list_is_still_two_numbers():
    assert {D(150), D(250)} <= amounts_in("150, 250") and D(150250) not in amounts_in("150, 250")


def _ready(brief, time_line):
    s = OrderSession(brief, NOW, listen=True)
    s.agent_said(ORDER)
    s.hear("Biryani Rs 900 each, delivery fee Rs 150, no tax, no minimum order, total Rs 1950.")
    assert s.add_item("chicken biryani", 2, D("900")).ok
    assert s.set_fees(D("150"), D("0")).ok
    assert s.set_minimum_order(D("0")).ok
    s.agent_said(DETAILS)
    s.hear(time_line)
    return s


def test_minutes_followed_by_rupees_are_not_a_time(brief):
    s = _ready(brief, "We deliver at nine fifty rupees extra.")
    r = s.confirm_order(D("1950"), 140)  # 21:50
    assert not r.ok and "has not said 140 minutes" in r.message


def test_minutes_said_as_a_time_still_are(brief):
    s = _ready(brief, "We can deliver by nine fifty.")
    assert "has not said" not in s.confirm_order(D("1950"), 140).message  # said; refused only as past 21:00


@pytest.mark.parametrize("line, price", [("One fifteen.", "115"), ("One and a half thousand.", "1500")])
def test_an_amount_starting_with_one_is_not_the_price_of_one(make_brief, line, price):
    s = OrderSession(make_brief(budget_pkr=D("200")), NOW, listen=True)  # over budget, so the question is asked
    s.agent_said(ORDER)
    s.hear(line)
    r = s.add_item("chicken biryani", 2, D(price))
    assert not r.ok and "for one chicken biryani, or for the whole order" in r.message, r.message


def test_one_item_at_one_fifteen_is_still_the_price_of_one(make_brief):
    s = OrderSession(make_brief(budget_pkr=D("200")), NOW, listen=True)
    s.agent_said(ORDER)
    s.hear("One chicken biryani is one fifteen.")
    assert "for one chicken biryani, or for the whole order" not in s.add_item("chicken biryani", 2, D("115")).message


# -- User Story 3: a clear yes

@pytest.mark.parametrize("line", ["Yes, hundred percent.", "Yes, a hundred percent.", "Yes, 100%.", "Yes, 100 percent."])
def test_hundred_percent_is_a_clear_yes(line):
    assert is_clear_yes(line)


@pytest.mark.parametrize("line", ["Yes, a hundred.", "Yes, 100.", "No, a hundred percent wrong.", "Yes, 100% more."])
def test_a_hundred_or_a_no_is_not(line):
    assert not is_clear_yes(line)


# -- the review

@pytest.mark.parametrize("line, minutes", [
    ("by nine thirty Rs 150 delivery fee", 120), ("at nine thirty rs 150 delivery", 120), ("by nine thirty pkr 150", 120),
    ("at nine o five rs 2250", 95),
])
def test_a_time_before_the_next_amount_is_still_a_time(brief, line, minutes):
    s = _ready(brief, line)
    assert "has not said" not in s.confirm_order(D("1950"), minutes).message


@pytest.mark.parametrize("text, readings", [
    ("Prices 20,50,100.", {20, 50100, 2050100}), ("Raita 50,70,120", {50, 70120, 5070120}),
])
def test_pakistani_grouping_adds_a_reading_and_keeps_the_old_ones(text, readings):
    assert {D(n) for n in readings} <= amounts_in(text)


def test_a_list_of_minutes_after_the_comma_keeps_no_fee():
    assert none_said_in("No delivery fee, 5,10,15 minutes") == {"delivery fee"}


def test_a_total_after_the_comma_makes_the_agent_ask():
    """FR-003: "No tax, that's 1950." may be the total or the tax: tax is not recorded as 0."""
    assert "tax" not in none_said_in("No tax, that's 1950.")


def test_joining_a_grouped_number_never_makes_a_none_stand_that_did_not():
    """The second review: either reading of the clause (joined or split at its commas) that is an amount cancels it."""
    assert "delivery fee" not in none_said_in("No delivery fee, 20,50,100 minutes")

