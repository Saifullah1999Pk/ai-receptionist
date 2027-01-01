# Tasks: A receptionist for any business, the clinic first

Each task: write the tests, see them fail, write the code, see everything pass, commit. Offline unit tests; no
Ollama. Paths are from the repository root.

## Phase 1: Setup

- [ ] T001 `order_agent/jobs/capabilities/agreement.py`: move `is_clear_yes`, `takes_back`, `says_done` and their
  helpers out of `order_agent/jobs/capabilities/ordering.py` unchanged; `ordering.py` imports and re-exports them.
  The existing tests are the check (no new behaviour). `pyproject.toml` names `google-auth` (already locked).

## Phase 2: Foundational (the folder, the rules, the connectors)

- [ ] T002 `tests/test_practice.py` (RED), then `order_agent/model/package.py` (the header: `id`, `kind`, `job`
  default `talk_to_order`, `capabilities`) and `order_agent/model/practice.py` (`Practice`, `DeskPolicies`,
  `Business`, `load_business`, `list_businesses`) per data-model.md: every rule there refused with the file and field
  named; `list_verticals` in `order_agent/model/vertical.py` skips folders whose `job` is not `talk_to_order`.
- [ ] T003 [P] `tests/test_slots.py` (RED), then `order_agent/model/slots.py`: `free_slots(practice, doctor_id,
  service_id, day, busy, now)` and `why_not(...)` per data-model.md "Slot"; time zones (server clock in UTC); and
  SC-002 over 500 seeded random calendars: never outside hours, in the past, within the notice, beyond the days
  ahead, or over a busy time.
- [ ] T004 [P] `tests/test_phone_numbers.py` (RED), then `order_agent/model/phone_numbers.py`: `whatsapp_number(text)`
  (`0300 1234567`, `+92 300 1234567`, `923001234567`, "oh three double oh..." digits in words) to `+923001234567`, or
  `None`; `spoken_digits(number)` ("0 3 0 0, 1 2 3, 4 5 6 7").
- [ ] T005 [P] `tests/test_connectors.py` (RED), then `order_agent/jobs/capabilities/connectors.py`: `Answer`,
  `Appointment`, the `Calendar` and `Messenger` protocols, `MemoryCalendar`, `MemoryMessenger`, `NoMessenger` per
  contracts/connectors.md.
- [ ] T006 `verticals/clinic/` (vertical.yaml, practice.yaml, policies.yaml: a made-up clinic, "Shifa Family Clinic
  (sample)", three doctors, four services) and `tests/fixtures/verticals/dentist/` (files only); both load in
  `tests/test_practice.py`.

## Phase 3: User Story 1 - Answer questions (P1)

- [ ] T007 [US1] `tests/test_front_desk.py` (RED): the job greets as an automated assistant, refuses an unknown
  capability or an unchecked enforced rule, ends only after the goodbye and the closing line, ends politely at the
  time limit, and answers Story 1's
  scenarios through `practice_info`; then `order_agent/jobs/capabilities/practice_info.py` (tool and the fee guard,
  research R4), `order_agent/jobs/capabilities/registry.py`, and `order_agent/jobs/front_desk/job.py` and
  `report.py` (GREEN). `tests/architecture.py` gets `jobs/front_desk`.

## Phase 4: User Story 2 - Book (P1)

- [ ] T008 [US2] `tests/test_appointments.py` (RED): Story 2's six scenarios with `MemoryCalendar` and
  `MemoryMessenger` (free times; prepare, read back heard in full, clear yes, save; re-check before saving; one new
  booking; `unknown` never said as booked, and the staff are sent a note about it; the message after, and a failed message said truthfully; the "booked" and
  "sent" claim guard); then `order_agent/jobs/capabilities/appointments.py` (GREEN).

## Phase 5: User Story 3 - Safety (P1)

- [ ] T009 [US3] `tests/test_care_safety.py` (RED): the emergency line in front of the next sentence (research R5),
  doses dropped, a question passed to staff and "will call back" only after `sent`, the clinic's phone number when it
  was not; then `order_agent/jobs/capabilities/care_safety.py` and `staff_handover.py`, and `reply_prefix` /
  `check_sentence` in the job's `spoken_text` (GREEN).

## Phase 6: User Story 4 - Find, move, cancel, confirm (P2)

- [ ] T010 [US4] `tests/test_appointments.py` (RED): Story 4's five scenarios (found by number and date only; a move
  frees the old time only once the new one is saved; cancel; confirm without a yes; ids only from `find_booking`);
  then `appointments.py` (GREEN).

## Phase 7: User Story 5 - Another business, no code (P2)

- [ ] T011 [US5] `tests/test_front_desk.py` (RED): the dentist fixture builds, answers and books from its own
  details; a folder naming a missing capability or an unchecked rule refuses to start; then the `front_desk`
  descriptor in `order_agent/jobs/registry.py` (page choices, `check()` at start) (GREEN). The pizza tests unchanged.

## Phase 8: The head (the real calendar and WhatsApp)

- [ ] T012 `tests/test_clinic_head.py` (RED, with a fake HTTP server on localhost, no internet): `GoogleCalendar`
  requests and event layout (research R7), `WhatsAppMessenger` request and answers, timeouts as `unknown`,
  `desk_view` falling back to memory and `NoMessenger`; then `order_agent/heads/livekit/clinic.py`, the settings in
  `order_agent/config.py` (contracts/settings.md) and the view in `order_agent/heads/livekit/server.py` (GREEN).

## Phase 9: Polish

- [ ] T013 `docs/clinic.md` (setting up the Google and Meta test accounts, the "hi" first, the live check),
  `verticals/README.md` (the front desk and its building blocks), `README.md` (what it does, the unit test count).
- [ ] T014 Text-mode check with the free LLM and the memory calendar (quickstart "Text mode"), written down in
  `research.md`; the full suite; secrets scan; push; pull request; review; fixes. No merge without Saif's OK.
- [ ] T015 Live check SC-001, once Saif has set up the Google and Meta test accounts (needs Saif).

## Dependencies

T001 first. T002 before T006, T007 and T011; T003, T004, T005 alongside each other after T001. T007 before T008-T011
(the job). T008 before T010 (same file). T009 after T007. T012 after T005. T013-T015 last. MVP: T001-T009 (answer,
book, stay safe).
