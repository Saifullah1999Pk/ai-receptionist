# Implementation Plan: An amount after a comma is the fee's

**Architecture:** two small changes. In `order_agent/model/rules.py`, `_none_stands` first looks at the clause right
after a leading comma (up to the next punctuation or fee word, as `_NONE_CUT` finds it): when the clause up to the
next punctuation is only an amount (figures or words, with "Rs", "rupees", "only" and the like; "Rs. 150" and
"1,000" read as one amount) of 10 or more, the "no ..." does not stand (the review: ending the clause at the next fee
word took "No tax, 150 delivery." for 150 of tax). Everything else keeps
today's reading (FR-002). In `voiceregress_calls.py`, `deliver_by(now)` gives the time two hours after `now` as
"HH:MM", and the join request uses it in place of "23:59".
**Spec:** `specs/019-fee-after-comma/spec.md`. **Constitution check:** passes. II: code still decides what was said.
III: tests first, in figures and in words. IV, V: nothing measured or published; offline only, no Ollama.

## Files and interfaces

| File | Holds |
| --- | --- |
| `order_agent/model/rules.py` | `_none_stands(said, rest)`: the amount right after a comma is the match's own |
| `voiceregress_calls.py` | `deliver_by(now: datetime) -> str`: two hours later, "HH:MM" |
| `tests/test_grounded_zero.py` | each line of the spec's User Story 1, in figures and in words |
| `tests/test_voiceregress_calls.py` | `deliver_by` at 23:44 and 18:00 |

## Review focus

1. No line that is "none" today for a reason other than the comma stops being none, except where an amount right after
   the comma is that fee's (FR-002); the 395 noise-replay cases behind `_NONE_CUT` keep passing.
2. A time or a quantity after the comma does not cancel a "none".
