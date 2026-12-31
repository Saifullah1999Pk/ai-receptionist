# Tasks: Prices heard as words

Each task: write the tests, see them fail, write the code, see everything pass, commit. No Ollama.

## Phase 1: User Story 1 - A price said in words is the price heard (P1)

**Independent test**: the gateway recogniser asks for words with punctuation; the unit suite passes.

- [x] T001 [US1] `tests/test_livekit_stt_chain.py` and `tests/test_replay_target.py`: the call's and the replay
  target's Deepgram options are `smart_format: False`, `numerals: False`, `punctuate: True`, all within
  `DeepgramOptions`, keeping the existing model and key-term assertions (FR-002) (RED), then `order_agent/heads/livekit/session_factory.py` `gateway_stt` and the docstrings of it
  and `build_stt` (GREEN); `uv run pytest -q` all pass (SC-004).
- [x] T002 [US1] Check review focus 1 by reading (found two: `model/rules.py` `_TIME_TAIL` and `_NO`, fixed test-first
  in `tests/test_grounded_zero.py`, FR-006): every reader of the call's text (prices, totals, minimum order,
  delivery minutes, times, quantities, help line) goes through `amounts_in` or the model, not Deepgram's figures; note
  the result in `specs/018-deepgram-words/research.md`.
- [x] T003 [P] [US1] `README.md`: the speech-recognition paragraph says Deepgram is asked for the words as said, and
  why (spec 018).

## Phase 2: User Story 2 - The fix is shown, not assumed (P1)

**Independent test**: the two audio tests pass 5 of 5 on this branch; the two scripted calls accept every price.

- [x] T004 [US2] Scratch project (outside the repository): the two audio tests replayed with this branch's recogniser,
  `--repeat 5` (SC-001, SC-002); the results in `specs/018-deepgram-words/research.md`.
- [x] T005 [US2] The two scripted calls again with this branch (test agent `order-agent-test`): no "has not said" refusal of a price said in
  words (SC-003); the result in `specs/018-deepgram-words/research.md`.

## Phase 3: Polish

- [x] T006 Secrets scan; push; pull request; CI green; review; fixes. Saif merges. (PR #23; review: 3 important, all
  fixed; re-review: ready, minor points in research.md.)

## Dependencies

T001 before T002-T005. T003 alongside T002. T004 before T005 (the cheaper proof first). T006 last.
