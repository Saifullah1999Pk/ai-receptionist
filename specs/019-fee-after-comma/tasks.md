# Tasks: An amount after a comma is the fee's

Each task: write the tests, see them fail, write the code, see everything pass, commit. Offline; no Ollama.

## Phase 1: User Story 1 - A fee said after a comma is that fee (P1)

**Independent test**: each line of the spec's User Story 1 gives its reading, in figures and in words.

- [x] T001 [US1] `tests/test_grounded_zero.py`: "No, delivery charges, 150." / "one fifty" / "150 rupees", "No, delivery
  charges, 150, total 2250.", "No, tax,
  250.", "No, minimum order, 1000." are not none (a 0 refused, the amount accepted); "No delivery fee, 45 minutes.",
  "No tax, delivery fee 150.", "No delivery fee, minimum order 1000.", "No delivery fee, two biryani." keep their
  reading (RED), then `_none_stands` in `order_agent/model/rules.py` (GREEN).

## Phase 2: User Story 2 - Test calls at any hour (P2)

**Independent test**: `deliver_by` at 23:44 and at 18:00.

- [x] T002 [P] [US2] `tests/test_voiceregress_calls.py`: `deliver_by(datetime(2026, 12, 31, 23, 44)) == "01:44"`,
  `deliver_by(datetime(2026, 12, 31, 18, 0)) == "20:00"` (RED), then `deliver_by` in `voiceregress_calls.py` and the
  join request uses it (GREEN). The web app's acceptance past midnight is the spec's assumption; the next live call
  confirms it.

## Phase 3: Polish

- [x] T003 README unit test count; the full suite; secrets scan; push; pull request; CI; review; fixes. Saif merges.

## Dependencies

T001 and T002 in either order (different files). T003 last.
