# Implementation Plan: Prices heard as words

**Architecture:** one setting in one place. `gateway_stt` (session_factory.py), which builds Deepgram for the call, for
the replay target (`call_gateway`) and for `compare_stt.py`, asks the gateway for `smart_format: False`,
`numerals: False` and `punctuate: True`, all explicit (the gateway documents punctuation as on by default and gives no
default for the other two). Amounts are read by `model/spoken_numbers.amounts_in`, which reads words, and
`as_rupees` leaves words alone; five checks looked for digits only and are made to read words too (FR-006: two found by T002, three by
the review).
**Spec:** `specs/018-deepgram-words/spec.md`. **Constitution check:** passes. I: the head's settings only; the
controller is untouched. II: code still decides which prices were said. III: the two tests that pin the options change
first (RED), then the code. IV: the numbers in research.md come from runs recorded there; the calls are synthetic
(Kokoro lines), their audio is not committed. V: free (LiveKit's free gateway credit, Gemini's free tier), no Ollama.

## Technical Context

Python 3.12, livekit-agents 1.9.1 (pinned), LiveKit Cloud inference gateway, `deepgram/nova-3`. Proof with voiceregress
0.25.0 (audio tests, scratch project, not committed).

## Files and interfaces

| File | Holds |
| --- | --- |
| `order_agent/heads/livekit/session_factory.py` | `gateway_stt(settings, hint, extra)`: the options above; docstrings of it and `build_stt` say "the words as said" |
| `order_agent/model/spoken_numbers.py` | `NUMBER_WORDS`: every word that says a number, for the checks below |
| `order_agent/model/rules.py` | `_TIME_TAIL` takes minutes in words; `_NO` stops at a number word as at a digit; `_CLOCK` reads minutes in words ("nine thirty"); `_ONE` is not the "one" of an amount ("one thousand ...") (FR-006) |
| `order_agent/jobs/capabilities/ordering.py` | `_NOT_A_YES` holds every number word (talk to order: "Yes, twenty please." is not a clear yes) |
| `tests/test_grounded_zero.py`, `tests/test_words_like_figures.py` | each case in words and in figures |
| `tests/test_livekit_stt_chain.py` | `test_gateway_options_are_ones_the_gateway_accepts`: the three options, still within `DeepgramOptions` |
| `tests/test_replay_target.py` | the replay target's recogniser has the same options as the call's |
| `README.md` | the speech-recognition paragraph: words as said, and why |
| `specs/018-deepgram-words/research.md` | the measurements before and after |

## Review focus

1. No reader of the call's text depends on figures from Deepgram: prices, totals, minimum order, delivery minutes,
   times, quantities, the help line's numbers.
2. Punctuation stays (sentences are split on it by the price and fee checks).
3. The replay target and `compare_stt.py` get the same recogniser as the call (one builder).
4. The audio and the scripted calls stay out of the repository.
