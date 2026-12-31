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
| `jobs/capabilities/ordering.py` `is_clear_yes`, `takes_back` (talk to order) | "Yes, 20 please" is not a plain yes | **wrong** beyond twelve (found by the review): "Yes, twenty please." and "Yes, a hundred." were clear yeses, "Twenty." did not take a yes back |
| `model/rules.py` `_CLOCK` (a clock time) | "by 9:30" is 21:30 | **wrong** (review): "by nine thirty" was 21:00, so 90 minutes, inside a 21:00 deadline, was taken as said |
| `model/rules.py` `_ONE` (the price of one item, spec 008 FR-003) | "1950." asks "for one, or the whole order?" | **wrong** (review): the "one" of "one thousand nine hundred and fifty" counted as one item, so the question was not asked |
| `controller/speech.py`, `jobs/help_line/guard.py`, `jobs/talk_to_order/guard.py` | the agent's own words | not the recogniser's text |

All five wrong ones are fixed, each with tests in words and figures (`tests/test_grounded_zero.py`,
`tests/test_words_like_figures.py`). The number words come from one list, `spoken_numbers.NUMBER_WORDS`. "zero" stays
one of them: "No, 0 delivery fee." was never "no fee" (the agent asks), so neither is "No, zero delivery fee.".

Words ground more amounts than figures: `amounts_in` gives every reading ("two fifty" is 250, and also 2, 50 and 52),
as it was designed to, so a price check is a little more lenient on words. Found and left for its own change (the same
in words and figures, older than this spec): "No, delivery charges, 150." counts as no delivery fee, as the comma cuts
the amount off.

Left as minor by the second review, each on the safe side or as before the change: "at nine fifty rupees extra" also
counts 21:50 as a said time (more lenient; the model must still send it); "Yes, hundred percent." is not a clear yes
(nor was "Yes, 100%."), so the agent asks again; an amount "one fifteen" still counts as the price of one item.

## Replays (voiceregress 0.25.0 audio tests from the two calls; LiveKit 1.9.1)

| Recogniser | "one fifty" | "six hundred and fifty" |
| --- | --- | --- |
| today's (`smart_format` and `numerals` on) | 0/3: heard "$1.50" | 3/3 (the call's mishearing does not come back from the recording) |
| words (both off) | 4/4: "Fine. Delivery is one fifty." | 1/1: "...chicken tikka for six hundred and fifty. Naan is sixty." |

An audio test judges the recogniser's own text, before the agent's `as_rupees` (which would read "$1.50" as 150): the
replays before the change are not counted as the bug; the calls are its evidence. The replays after it are SC-001 and
SC-002 (measured again after the change, below).

## After the change (2027-01-01, this branch)

**Replays (T004):** "one fifty" 5/5 and "six hundred and fifty" 5/5 pass on `deepgram/nova-3` with the branch's
recogniser (SC-001, SC-002 met).

**The two scripted calls again (T005):** every amount was written in words ("fourteen fifty", "six hundred and fifty",
"one hundred and fifty", "two thousand six hundred and twenty", "forty five minutes"). No tool result refused a price
said in words as not said (SC-003 met): call A recorded the fees and the minimum the first time; call B recorded "one
fifty" the first time. Neither call ended with an order, for reasons outside this spec:

- Call A: Gemini sent `plan_order` with the price under `unit_pkr`, not the tool's `unit_price_pkr` (the same model
  used the right name in the calls before), so the plan had no prices and was refused; the restaurant's script then
  said goodbye. With the right name, the same lines in words ground the plan: `tests/test_prices_in_words.py`.
- Call B: the terse restaurant never says the dishes' prices; the agent's guesses (1200, 1110) were rightly refused.
  voiceregress's `fees-first` rule flagged three `plan_order` attempts before the fees, each refused by the agent's
  code (the model's order of steps, as before the change).
