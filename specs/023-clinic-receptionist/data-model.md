# Data model: spec 023

All models are strict pydantic (unknown fields refused, with the file and field named). Money is `Decimal`; times
are in the practice's time zone.

## Package header (`vertical.yaml`, `model/package.py`)

| Field | Rule |
|---|---|
| `id` | lowercase letters, digits, `_`; matches the details' `id` |
| `kind` | free text (`pizza`, `clinic`, `dentist`) |
| `job` | `talk_to_order` (default) or `front_desk` |
| `capabilities` | at least one name |
| other fields | read by the job: talk-to-order `catalogue`, `policies`; front desk `details`, `policies` |

## Practice details (`practice.yaml`, `model/practice.py`)

| Field | Rule |
|---|---|
| `id`, `name`, `address`, `phone` | required, non-empty; `phone` as the clinic gives it |
| `timezone` | a real zone (`Asia/Karachi`) |
| `currency` | 3 letters (`PKR`) |
| `sample` | true for a made-up practice (shown on the page) |
| `hours` | weekday (`mon`..`sun`) to `"HH:MM-HH:MM"`, for the front desk's own answer; a missing day is closed |
| `emergency.number` | required (`1122`) |
| `emergency.words` | at least one phrase (`chest pain`, `can't breathe`, `unconscious`, `bleeding heavily`) |
| `provider_word` | what the people on `providers` are called (`doctor`, `dentist`, `stylist`); default `provider` |
| `providers[]` | `id`, `name`, `role`, `fee` (Decimal > 0), `hours` (weekday to one or more `"HH:MM-HH:MM"`, no overlap), `also` (other words for the name) |
| `services[]` | `id`, `name`, `minutes` (5-240), `providers` (ids that offer it, at least one, each a real provider), `fee` (optional; else the provider's fee) |
| `booking.notice_minutes` | default 60 |
| `booking.days_ahead` | default 14, 1-90 |

Ids are unique within their list. A service may not name a provider who does not exist.

The building blocks' code names no industry (the architecture test of spec 015 FR-012 forbids "doctor" and "clinic" in
`jobs/capabilities/`): the folder lists its doctors as `providers` with `provider_word: doctor`, so a salon is the same
folder with `provider_word: stylist`.

## Front-desk policies (`policies.yaml`)

`limits`: `max_call_minutes` (> 0), `answer_seconds` (> 0, how long the calendar and WhatsApp get to answer).
`enforced` and `guidance`: the same `Policy` (`id`, `rule`) as the pizza shop's. `to_decide`: free text.

## Business (`model/practice.py`)

`id`, `kind`, `job`, `capabilities`, `practice`, `policies`, `folder`. Made by `load_business(folder)`;
`list_businesses(root, job="front_desk")` loads every front-desk folder under `root`, sorted by id.

## Slot (`model/slots.py`)

`doctor_id`, `service_id`, `start`, `end` (aware datetimes in the practice's zone). Free when it lies inside one of
the doctor's hours that day, overlaps no busy interval for that doctor, starts at least `notice_minutes` after now
and on a day at most `days_ahead` after today. Slots start on the service's length from the start of each hours
range.

## Appointment (`jobs/capabilities/connectors.py`)

| Field | Rule |
|---|---|
| `id` | the calendar's id; empty before it is created |
| `business_id`, `provider_id`, `service_id` | as in the folder |
| `start`, `end` | aware datetimes |
| `patient_name` | 1-80 characters |
| `phone` | E.164, `+923` and 9 digits |
| `status` | `booked`, `confirmed`, `cancelled` |

## A pending change (inside `appointments`)

`kind` (`new`, `move`, `cancel`), the appointment as it would be after the change, the found appointment it changes
(move, cancel), the read-back text, whether the read-back was heard in full, and the yes. States: **open** →
`read_back` heard in full → **read back** → clear yes → **saving** → `done` (**saved**) / `failed` (**open**, said) /
`unknown` (**unknown**, not retried). Any new `prepare_*` replaces the pending change and returns to **open**.

## Report (`jobs/front_desk/report.py`)

`outcome` (`booked`, `changed`, `passed_on`, `answered`, `dropped`, `time_limit`, `unconfirmed`), `reason`,
`business_id`, `appointments` (each change made, with the calendar's answer), `messages` (recipient masked to its last
4 digits, kind, answer), `staff_requests`, `lookups`, `refused` tool calls, `blocked_sentences`, `emergency_lines`
(how often said), `transcript`, `started_at`, `ended_at`.
