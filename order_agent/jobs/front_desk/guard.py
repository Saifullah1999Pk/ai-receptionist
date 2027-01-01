"""The front desk's money guard (spec 023 FR-006, research R4): ``practice-fees``.

A receptionist says times, dates and phone numbers all the time, so only money is judged. A number is money when a
currency word is next to it ("2000 rupees", "Rs 750"), or when it is 100 or more in a sentence about fees or cost. A
money number must be one of the business's fees. A clock time said in words ("eleven thirty") and a year ("2027") are
not money. The numbers are read as the help line's price guard reads them.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from decimal import Decimal

from order_agent.jobs.help_line.guard import PriceGuard
from order_agent.model.spoken_numbers import amounts_in

_CURRENCY = r"(?:rs\.?|pkr|rupees?|inr|usd|dollars?|gbp|pounds?|eur|euros?)"
_MONEY_SENTENCE = re.compile(rf"\b(?:fees?|costs?|charges?|charged|price[sd]?|pay|paid|payment|{_CURRENCY})(?!\w)", re.I)
_HOUR_WORDS = frozenset("one two three four five six seven eight nine ten eleven twelve".split())
_UNITS = "one two three four five six seven eight nine".split()
_MINUTE_WORDS = (frozenset("five ten fifteen twenty thirty forty forty-five fifty".split())
                 | {f"{tens} {unit}" for tens in ("twenty", "thirty", "forty", "fifty") for unit in _UNITS}
                 | {f"oh {unit}" for unit in _UNITS})


def _clock_in_words(text: str) -> bool:
    """ "eleven thirty", "four fifteen", "nine oh five": an hour word and a minute word."""
    words = text.lower().split()
    return len(words) >= 2 and words[0] in _HOUR_WORDS and " ".join(words[1:]) in _MINUTE_WORDS


_MONTHS = "january february march april may june july august september october november december"
# A year is a year only after a month, "year" or "in" ("5 January 2027", "in 2027"): 2050 alone in a money sentence is
# money (the review of 2027-01-02)
# not "of" or "for": "a fee of 2050" is money; "the fee for 2027" is dropped, the safe side (the second re-review)
_BEFORE_A_YEAR = re.compile(rf"\b(?:{'|'.join(_MONTHS.split())}|year|in|since|valid\s+for)\s*,?\s*$", re.I)


def _value(text: str) -> Decimal | None:
    found = amounts_in(text)
    return max(found) if found else None


class MoneyGuard:
    def __init__(self, amounts: Iterable[Decimal]) -> None:
        self._amounts = set(amounts)
        self._reader = PriceGuard(self._amounts, minutes=())

    def check(self, sentence: str) -> str | None:
        """None if the sentence may be said; else why not."""
        if not _MONEY_SENTENCE.search(sentence):
            return None
        lowered = sentence.lower()
        for text in self._reader.unknown_amounts(sentence):
            value = _value(text)
            if value is None or value in self._amounts:
                continue
            at = lowered.find(text.lower())
            after = lowered[at + len(text):] if at >= 0 else ""
            before = lowered[:at] if at >= 0 else ""
            next_to_currency = bool(re.match(rf"\s*{_CURRENCY}(?!\w)", after) or re.search(rf"{_CURRENCY}\s*$", before))
            year = 1900 <= value <= 2100 and text.isdigit() and bool(_BEFORE_A_YEAR.search(before))
            if next_to_currency or (value >= 100 and not _clock_in_words(text) and not year):
                return f"an amount that is not a fee ({text})"
        return None
