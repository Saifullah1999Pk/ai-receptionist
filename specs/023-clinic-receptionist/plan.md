# Implementation Plan: A receptionist for any business, the clinic first

**Branch**: `023-clinic-receptionist` (from `main`; independent of PR #27) | **Date**: 2027-01-02 | **Spec**: [spec.md](spec.md)

## Summary

A general **front desk** job that runs whatever building blocks (capabilities) a business folder lists, and four new
capabilities for practices: `practice_info`, `appointments`, `staff_handover` and `care_safety`. The calendar and
WhatsApp are **connectors** (outside systems), as the website's cart is for the pizza shop: small interfaces in
`jobs/capabilities/`, in-memory stand-ins for tests and evals, and the real Google Calendar and WhatsApp Cloud API
clients in `heads/livekit/`. A made-up clinic ships in `verticals/clinic/`; a dentist folder in the test fixtures
proves a second practice needs no code. The pizza shop's job, files and tests are untouched.

## Technical Context

- **Language**: Python 3.12 (uv). **No new dependency**: `google-auth` 2.63.1 (service-account tokens) and `aiohttp`
  3.14.5 are already installed with `livekit-agents[google]`; `pyproject.toml` names `google-auth` directly since the
  head now imports it (same lock, no version change). `tzdata` is present for `Asia/Karachi` on Windows.
- **Storage**: none of our own. Appointments live in the clinic's Google Calendar; call reports as JSON in
  `reports/`, as for every job.
- **Testing**: pytest, offline. The calendar, messenger and clock are stand-ins; the slot rules are also checked over
  many seeded random calendars (SC-002) with the standard library's `random`, no new tool.
- **Platforms**: Windows 11 (development), Ubuntu (server).
- **Outside services, free** (research R1): Google Calendar API (no charge at this volume), WhatsApp Cloud API test
  number (no payment method; recipients added by hand).

## Constitution Check

| Principle | Result |
|---|---|
| I Headless MVC | PASS: the folder, practice details, slots and phone numbers are pure `model/`; capabilities and the job import only `model/` and `controller/` types; the Google and Meta clients are in `heads/livekit/`; `tests/architecture.py` gets the new job layer. |
| II The LLM talks, code decides | PASS: bookings change only through tools; free times, the yes, the re-check before saving, the "done only after the calendar says so" rule, the emergency line and the blocked sentences are code, each with tests; fees are `Decimal`. |
| III Test-first | PASS: every task starts with failing tests; no network in unit tests. |
| IV Evidence over judgement | PASS: SC-001 is a recorded live check; the rest are deterministic tests. |
| V Free, safe, honest | PASS: free services only; keys only in `.env`; a made-up clinic and synthetic patients. |

Post-design re-check: PASS, no deviation (Complexity Tracking empty).

## Design

**The folder** (research R2). `vertical.yaml` gains `job` (default `talk_to_order`, so pizza's file is unchanged).
`model/package.py` reads only the header (`id`, `kind`, `job`, `capabilities`) so each job reads its own files:
`list_verticals` keeps only talk-to-order packages; `list_businesses(root, job)` loads front-desk ones through
`model/practice.py` (details and policies; [data-model.md](data-model.md)).

**Pure rules in `model/`.**
- `model/slots.py`: free times from the doctor's weekly hours, the service's length, the calendar's busy times, the
  notice and the days ahead (FR-007); `why_not(slot, ...)` gives a plain reason a time cannot be booked (FR-009).
- `model/phone_numbers.py`: a spoken or written Pakistani mobile number to E.164 (`+923XXXXXXXXX`) or `None`, and its
  digit-by-digit reading for the read-back.

**Connectors (`jobs/capabilities/connectors.py`)** ([contracts/connectors.md](contracts/connectors.md)).
`Calendar` (`busy`, `find`, `create`, `update`) and `Messenger` (`send`), each answer `done`, `failed` with a reason,
or `unknown`; an `Appointment` value. Stand-ins: `MemoryCalendar`, `MemoryMessenger` (records, answers `sent`) and
`NoMessenger` (answers `failed: WhatsApp is not set up on this server`).

**Capabilities** (tools in [contracts/tools.md](contracts/tools.md)). A factory per name in
`jobs/capabilities/registry.py`, built from the business and its connectors, so a folder picks them by name (FR-003).
Two optional members are added to the capability interface, found with `getattr` so catalog and ordering need no
change: `check_sentence(sentence) -> str | None` (a reason to drop it) and `reply_prefix() -> str | None` (an exact
line the next reply must start with).
- `practice_info`: `practice_info(query)`; blocks a money sentence whose amount is not a fee (FR-006, research R4).
- `appointments`: free times, prepare, read back, save, find, confirm; the read-back-then-clear-yes state machine
  reuses `is_clear_yes` and `takes_back`, moved unchanged from `ordering.py` to `capabilities/agreement.py` (ordering
  re-exports them). After the calendar confirms a booking, move or cancellation, it sends the patient's message
  through the `Messenger` (FR-014, FR-015). Blocks "booked"/"moved"/"cancelled"/"sent" claims before the answer
  (SC-005).
- `staff_handover`: `pass_to_staff(name, phone, question)` sends to the staff number; a claim of "will call you back"
  before `sent` is blocked (FR-018).
- `care_safety`: emergency words in the patient's line make the next reply start with the emergency line (FR-017,
  research R5); sentences with a medicine dose are dropped (FR-016).

**The job (`jobs/front_desk/`).** `FrontDeskJob(business, connectors, clock)`: builds the listed capabilities, refuses
to start on an unknown one or an enforced rule nobody checks (FR-002), greets as an automated assistant (FR-019), has
the time limit and the closing line, runs every capability's `check_sentence` and `reply_prefix` in `spoken_text`,
ends only after the patient's goodbye, and writes a `FrontDeskReport` (FR-020). The whole-call rules (closing line,
end_call refusals, filler "Okay.") follow `TalkToOrderJob`'s tested patterns.

**Registry and head.** `jobs/registry.py` gets a `front_desk` descriptor on the call page (FR-021): one choice per
front-desk business, its doctors as a section, its address, phone and hours as facts. `heads/livekit/clinic.py`:
`GoogleCalendar` and `WhatsAppMessenger` (aiohttp), and `desk_view(settings, business_id)`, which gives the real
connectors when their settings are set, else one `MemoryCalendar` per business for the server's life and
`NoMessenger`, with a warning in the log. `server.py` passes that view for a front-desk call, as it passes the cart
for talk-to-order. Settings in [contracts/settings.md](contracts/settings.md).

## Project Structure

### Documentation (this feature)

```text
specs/023-clinic-receptionist/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── checklists/requirements.md
└── contracts/ tools.md, connectors.md, settings.md
```

### Source Code

```text
order_agent/model/package.py, practice.py, slots.py, phone_numbers.py        (new)
order_agent/model/vertical.py                                                 (list_verticals: talk-to-order only)
order_agent/jobs/capabilities/agreement.py, connectors.py, registry.py,
    practice_info.py, appointments.py, staff_handover.py, care_safety.py      (new)
order_agent/jobs/capabilities/ordering.py                                     (imports agreement; no behaviour change)
order_agent/jobs/front_desk/__init__.py, job.py, report.py                   (new)
order_agent/jobs/registry.py                                                  (front_desk descriptor)
order_agent/heads/livekit/clinic.py                                           (new)
order_agent/heads/livekit/server.py, order_agent/config.py                    (the view; settings)
verticals/clinic/vertical.yaml, practice.yaml, policies.yaml                  (new)
tests/fixtures/verticals/dentist/...                                          (new, files only)
tests/test_practice.py, test_slots.py, test_phone_numbers.py, test_appointments.py, test_front_desk.py,
    test_care_safety.py, test_clinic_head.py                                  (new)
tests/architecture.py, README.md, verticals/README.md, docs/clinic.md         (updated / new guide)
```

## Review Focus

1. Time zones: free times, "an hour from now" and the calendar's times all in the practice's zone, also when the
   server's clock is UTC (Ubuntu).
2. A move is one change: the old time is freed only if the new one was saved; an `unknown` answer changes nothing
   more and is never retried.
3. The yes: a yes before the read-back was heard in full, or to a different pending change, never saves.
4. The guards must not block normal sentences: times ("11:30"), dates, and the phone number's digits in the
   read-back pass; only money amounts and doses are judged.
5. The pizza shop: its folder, job and the 3,500-odd existing tests unchanged (FR-004, SC-006).

## Complexity Tracking

None.
