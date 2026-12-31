# Implementation Plan: The number gaps left by specs 018 and 019

**Architecture:** each gap is fixed where its reading is made, with no new layer.

- `order_agent/model/spoken_numbers.py` `_HALF`: "N and a half" before a large number ("one and a half thousand").
- `order_agent/model/spoken_numbers.py` `_DIGITS`: Pakistani grouping ("1,50,000", "12,50,000") is one number, as
  western grouping is; "150, 250" (a space after the comma) stays two.
- `order_agent/model/rules.py`, in `_none_stands`'s comma branch: "it's", "it is", "that's", "that is" may lead the
  amount; the clause also ends at a "no"/"not" (a new "no ..." with the punctuation lost); `_AMOUNT_GLUE` joins
  Pakistani grouping too.
- `rules.py` `_CLOCK`: minute words are not taken as minutes when a currency word follows ("nine fifty rupees").
- `rules.py` `_ONE`: not the "one" of "one fifteen" (teens) or "one and a half thousand".
- `order_agent/jobs/capabilities/ordering.py` `_answer_words`: "hundred percent", "a hundred percent", "100%",
  "100 percent" are read as "absolutely" (a yes word) before the check for numbers.

**Spec:** `specs/020-number-gaps/spec.md`. **Constitution check:** passes. II: code still decides what was said.
III: tests first, each in figures and in words where both exist. IV, V: offline, free, no Ollama.

## Files and interfaces

| File | Holds |
| --- | --- |
| `order_agent/model/spoken_numbers.py` | `_DIGITS` |
| `order_agent/model/rules.py` | `_none_stands`, `_AMOUNT_GLUE`, `_CLOCK`, `_ONE` |
| `order_agent/jobs/capabilities/ordering.py` | `_answer_words` |
| `tests/test_number_gaps.py` | every scenario of the spec |

## Review focus

1. FR-002: no other reading changes; in particular `amounts_in` on comma lists and on western grouping.
2. The "no" end of the clause: a "no" after the amount ("150 no tax") versus inside a word.
3. "hundred percent" as a yes cannot turn "a hundred percent more" or "no, a hundred percent wrong" into one.
