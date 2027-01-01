"""A patient's WhatsApp number, as said or written, in one form (spec 023 FR-008; edge case "heard unclearly")."""

import pytest

from order_agent.model.phone_numbers import local_form, masked, spoken_digits, whatsapp_number


@pytest.mark.parametrize("text", [
    "03001234567", "0300 1234567", "0300-123-4567", "+92 300 1234567", "923001234567", "0092 300 1234567",
    "+92 (300) 123 4567", "3001234567",
    "zero three zero zero one two three four five six seven",
    "oh three double oh one two three four five six seven",
    "0 3 0 0, 1 2 3, 4 5 6 7",
    "It's 0300 1234567.",
])
def test_the_ways_a_number_is_given(text):
    assert whatsapp_number(text) == "+923001234567"


def test_triple_and_words_and_figures_mixed():
    assert whatsapp_number("oh three triple one, 2 2 2 three three three") == "+923111222333"
    assert whatsapp_number("0 3 triple one 222 333") == "+923111222333"


@pytest.mark.parametrize("text", [
    "", "hello", "0300123456", "030012345678", "0423 1234567", "+44 7700 900123", "051 111 222 333",
    "12345", "0300 1234567 and 0321 7654321",
])
def test_what_is_not_one_pakistani_mobile_number(text):
    assert whatsapp_number(text) is None


def test_the_read_back_and_the_forms_shown():
    assert spoken_digits("+923001234567") == "0 3 0 0, 1 2 3, 4 5 6 7"
    assert local_form("+923001234567") == "0300 1234567"
    assert masked("+923001234567") == "****4567"
