# Research: Prices heard as words

## The calls (2026-12-31, scripted; the restaurant's lines are fixed text spoken by Kokoro)

| Said | Heard on the call (after the agent's `as_rupees`) | What `amounts_in` reads | What happened |
| --- | --- | --- | --- |
| "chicken tikka for six hundred and fifty" | "chicken tikka for 6 150" | 6, 60, 150 | 650 refused; the agent gave up the order |
| "Delivery is one fifty" | "Delivery is 1 50" | 1, 50 | 150 refused; the restaurant said it again |

`amounts_in` reads the words as said: "one fifty" 150 (with 1, 50, 51), "six hundred and fifty" 650, "fourteen fifty"
1450. It cannot read the figures above: "1 50" is two numbers, "6 150" three.

## Decision

- **Decision:** Deepgram is asked for words (`smart_format: False`, `numerals: False`), with punctuation kept
  (`punctuate: True`).
- **Rationale:** the agent already reads spoken numbers; the figures are Deepgram's formatting, and they come out in
  more than one shape ("1 50" on the call, "$1.50" in replays of the same audio). The same model, the same key terms,
  no other cost.
- **Alternatives considered:** reading "1 50" and "6 150" as one number in `amounts_in` (a guess: "6 150" may be 650 or
  6150, and "$1.50" is another shape again); another provider through the gateway (AssemblyAI `u3-rt-pro` and
  Speechmatics `enhanced` heard both lines right, but write "600 rupees" as "₹600", and change cost and timing).

## Every reader of the restaurant's words (T002, 2027-01-01)

Read by hand, each digit-only pattern in `order_agent/` that sees the call's text, then each case tried in words and
in figures:

| Where | Reads | In words before the fix |
| --- | --- | --- |
| `model/spoken_numbers.amounts_in` (prices, totals, fees, minimum, the acknowledgement, the menu parser, the help line) | amounts | right |
| `model/rules.py` `_HOURS`, `_CLOCK`, the delivery-time check | times | right ("forty-five minutes" already tested) |
| `model/rules.py` `_NONE_CANCEL`, `_NUMBER_TAIL` (an amount after the fee) | "no fee" | right |
| `model/rules.py` `_bare_no` / `_TIME_TAIL` | "No. 45 minutes." is a bare no | **wrong**: "No. Forty five minutes." was not |
| `model/rules.py` `_NO` (an amount between "no" and the fee) | "No, 150 delivery fee." is not "no fee" | **wrong**: "No, one fifty delivery fee." was "no delivery fee", and a fee of 0 would have been accepted; the same for tax and the minimum order |
| `jobs/capabilities/ordering.py` `is_clear_yes` (talk to order) | "Yes, 2 please" is not a plain yes | right ("Yes, two please" is not one either) |
| `controller/speech.py`, `jobs/help_line/guard.py`, `jobs/talk_to_order/guard.py` | the agent's own words | not the recogniser's text |

Both wrong ones are fixed, each with tests in words and figures (`tests/test_grounded_zero.py`).

## Replays (voiceregress 0.25.0 audio tests from the two calls; LiveKit 1.9.1)

| Recogniser | "one fifty" | "six hundred and fifty" |
| --- | --- | --- |
| today's (`smart_format` and `numerals` on) | 0/3: heard "$1.50" | 3/3 (the call's mishearing does not come back from the recording) |
| words (both off) | 4/4: "Fine. Delivery is one fifty." | 1/1: "...chicken tikka for six hundred and fifty. Naan is sixty." |

An audio test judges the recogniser's own text, before the agent's `as_rupees` (which would read "$1.50" as 150): the
replays before the change are not counted as the bug; the calls are its evidence. The replays after it are SC-001 and
SC-002 (measured again after the change, below).
