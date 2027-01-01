# Research: spec 023

## R1. Free outside services (checked 2027-01-02)

- **Decision**: Google Calendar API through a service account the test calendar is shared with; WhatsApp Cloud API
  through Meta's free test business number, with plain text messages.
- **Rationale**: Google's quota page says the Calendar API is at no additional cost (a newer pricing page describes a
  daily no-charge allowance of 1,000,000 requests, far above a demo). Meta's Cloud API guide generates a test
  business number that needs no payment method; recipients are added by hand (up to 5).
  A plain text message reaches a user only inside the 24 hours after they last wrote to the business number, so for
  the demo the patient's phone sends "hi" to the test number first ([docs/clinic.md](../../docs/clinic.md)). A
  message that is refused is reported truthfully (FR-015), so a closed window is visible, not hidden.
- **Alternatives**: SMS (Twilio trial): paid after the trial credit, and Awais asked for WhatsApp first. WhatsApp
  message templates (work outside the 24 hours): need a template approved per business; a later step if the demo
  needs it. OAuth with Saif's own Google account: a refresh token to keep; a service account is simpler and can only
  see the calendar shared with it.
- Sources: developers.google.com/calendar/quota, developers.google.com/calendar/pricing,
  developers.facebook.com/documentation/business-messaging/whatsapp/get-started,
  developers.facebook.com/documentation/business-messaging/whatsapp/pricing.

## R2. One folder format, each job its own files

- **Decision**: `vertical.yaml` names its `job`; a header reader looks only at `id`, `kind`, `job` and
  `capabilities`; each job loads its own files. Pizza's `vertical.yaml` stays as is (`job` defaults to
  `talk_to_order`).
- **Rationale**: the pizza loader is strict (unknown fields refused), and a practice has no menu. A header shared by
  all businesses keeps one folder format without making the menu model optional everywhere.
- **Alternatives**: one model with every field optional (weak checks for both); a second root folder for practices
  (two places to look for a business).

## R3. WhatsApp and the calendar are connectors, not capabilities

- **Decision**: the design's "messages" building block becomes a `Messenger` connector, used by `appointments`
  (the patient's message) and `staff_handover` (the staff's). The calendar is a `Calendar` connector.
- **Rationale**: spec 015's layers already say what talks to an outside system is a connector; two capabilities need
  the same messenger, and neither should depend on the other. A folder still picks behaviour by capability.

## R4. The fee guard judges only money

- **Decision**: a sentence is judged for fees only when it has a money word (rupees, Rs, PKR, fee, fees, cost,
  costs, charge, price, pay); in it, each number of 100 or more must be a fee in the folder, or part of a clock time.
  Other numbers (times, dates, the phone number's digits) are not judged.
- **Rationale**: the pizza guard drops every number the menu does not hold; a receptionist says times, dates and
  phone numbers all the time. Fees in the folder are 100 or more; a count or a time is smaller.
- **Alternatives**: the pizza guard with the calendar's numbers added (would still drop the phone number's digits).

## R5. The emergency line is put in by code

- **Decision**: when the patient's line has an emergency word or phrase from the folder, `care_safety` holds the
  emergency line ("If this is an emergency, call 1122 now."); the job puts it in front of the next sentence the agent
  says, unless that sentence already names the emergency number. The instructions also tell the agent to say it.
- **Rationale**: FR-017 must not depend on the LLM. Matching words can over-trigger ("no chest pain"); saying the line
  when not needed is safe, missing it is not.

## R6. One new booking per call; a booking found by number and date

- **Decision**: at most one new booking per call (FR-011); moves, cancellations and confirmations of found bookings
  are not limited. `find_booking(phone, date)` returns only bookings this agent made (marked in the event) for that
  number on that day.
- **Rationale**: it mirrors the restaurant's "one order per call" and keeps a misheard yes from booking twice.

## R7. Calendar events

- **Decision**: one calendar per business (its id in the settings, not the folder). An event this agent makes has the
  summary "Doctor: service: patient", the patient's number in the description, and private extended properties
  `agent=ai-receptionist`, `doctor`, `service`, `phone`, `status`. An event without a `doctor` property (a block the
  clinic added by hand) makes that time busy for every doctor.
- **Rationale**: staff can read the calendar as is; the agent can find its own bookings by property.

## Analysis (speckit-analyze, 2027-01-02)

Every FR-001 to FR-022 and SC-001 to SC-006 has a task. Two gaps, fixed in tasks.md and contracts/connectors.md: Story
2 scenario 6 ("staff are told" when the calendar does not answer) had no task (medium: T008 now sends the staff a
note through `DeskConnectors`), and the time limit (FR-020) was not named in T007 (low). No constitution conflict.

## R8. Decisions made while building (2027-01-02)

- **Providers, not doctors.** The architecture test of spec 015 (FR-012) forbids "doctor" and "clinic" in
  `jobs/capabilities/`. The folder lists `providers` with a `role` and says what they are called
  (`provider_word: doctor`), so the same building blocks serve a dentist or a salon.
- **The fee guard is the job's.** Capabilities may not import the help line's number reader (a job), and the pizza
  shop's price guard is its job's too; so `practice-fees` is a front-desk rule (`jobs/front_desk/guard.py`), as
  `menu-prices` is talk-to-order's. R4's rule is unchanged, with "next to a currency word" judged at any size.
- **Busy times are not appointments.** `Calendar.busy` returns `model/slots.py`'s `Busy` (start, end, provider), so
  the business's own blocks need no patient.
