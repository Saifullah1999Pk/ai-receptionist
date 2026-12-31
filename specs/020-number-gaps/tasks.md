# Tasks: The number gaps left by specs 018 and 019

Each task: write the tests, see them fail, write the code, see everything pass, commit. Offline; no Ollama.

## Phase 1: User Story 1 - A fee said is never "no fee" (P1)

- [x] T001 [US1] `tests/test_number_gaps.py`: the five scenarios of User Story 1 (RED), then `_none_stands` and
  `_AMOUNT_GLUE` in `order_agent/model/rules.py` (GREEN; T002 first for the lakh).

## Phase 2: User Story 2 - Prices and times read as meant (P2)

- [x] T002 [US2] `tests/test_number_gaps.py`: Pakistani grouping in `amounts_in` (RED), then `_DIGITS` in
  `order_agent/model/spoken_numbers.py` (GREEN).
- [x] T003 [US2] `tests/test_number_gaps.py`: "at nine fifty rupees extra" is no said time, "by nine fifty" is (RED),
  then `_CLOCK` in `order_agent/model/rules.py` (GREEN).
- [x] T004 [US2] `tests/test_number_gaps.py`: "One fifteen." / "One and a half thousand." ask "for one, or the whole
  order?" (RED), then `_ONE` in `order_agent/model/rules.py` (GREEN).

## Phase 3: User Story 3 - A clear yes (P3)

- [x] T005 [P] [US3] `tests/test_number_gaps.py`: "Yes, hundred percent." / "Yes, 100%." are clear yeses, "Yes, a
  hundred." / "Yes, 100." / "No, a hundred percent wrong." are not (RED), then `_answer_words` in `order_agent/jobs/capabilities/ordering.py` (GREEN).

## Phase 4: Polish

- [ ] T006 README unit test count; the full suite; secrets scan; push; pull request; CI; review; fixes; merge (Saif:
  "do what you think is best").

## Dependencies

T002 before T001's lakh line. T003 and T004 touch the same file as T001: one after another. T005 alongside. T006 last.
