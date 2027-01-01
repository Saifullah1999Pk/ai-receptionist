"""A patient's WhatsApp number (spec 023 FR-008): a Pakistani mobile number, as said or written, in one form.

``whatsapp_number`` reads every digit in the text, in figures or words ("oh three double oh ..."), and gives the number
as ``+923XXXXXXXXX``, or None when the digits are not exactly one Pakistani mobile number (a landline, a foreign
number, a digit too many or too few, two numbers). ``spoken_digits`` is how the read-back says it, digit by digit.
"""

from __future__ import annotations

import re

_WORDS = {"zero": "0", "oh": "0", "o": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
          "seven": "7", "eight": "8", "nine": "9"}
_REPEAT = {"double": 2, "triple": 3}
_TOKEN = re.compile(r"\d+|[a-z]+")


def _digits(text: str) -> str:
    found: list[str] = []
    repeat = 1
    for token in _TOKEN.findall(text.lower()):
        if token in _REPEAT:
            repeat = _REPEAT[token]
            continue
        digits = token if token.isdigit() else _WORDS.get(token, "")
        if digits:
            found.append(digits[0] * repeat + digits[1:])
        repeat = 1
    return "".join(found)


def whatsapp_number(text: str) -> str | None:
    digits = _digits(text or "")
    if digits.startswith("0092"):
        digits = digits[2:]
    if len(digits) == 11 and digits.startswith("03"):
        digits = "92" + digits[1:]
    elif len(digits) == 10 and digits.startswith("3"):
        digits = "92" + digits
    if len(digits) == 12 and digits.startswith("923"):
        return "+" + digits
    return None


def local_form(number: str) -> str:
    """``+923001234567`` as people in Pakistan write it: ``0300 1234567``."""
    local = "0" + number.removeprefix("+92")
    return f"{local[:4]} {local[4:]}"


def spoken_digits(number: str) -> str:
    """Digit by digit, in the 4-3-4 groups people say it in: ``0 3 0 0, 1 2 3, 4 5 6 7``."""
    local = "0" + number.removeprefix("+92")
    return ", ".join(" ".join(group) for group in (local[:4], local[4:7], local[7:]))


def masked(number: str) -> str:
    """For reports: only the last four digits."""
    return "*" * 4 + number[-4:]
