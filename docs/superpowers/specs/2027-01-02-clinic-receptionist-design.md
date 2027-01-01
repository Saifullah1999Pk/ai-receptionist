# A receptionist for any business: the clinic first

Date: 2027-01-02. Agreed with Saif in conversation the same day; the ask is Awais's (2027-01-01). Items marked
*(my call)* are mine, for Saif to check while reading.

## Why

Awais: "AI receptionist for clinics and dentists. Answers incoming calls 24/7. Books, reschedules and confirms
appointments. Answers doctor timings, fees and location questions. Transfers urgent or clinical questions to staff.
Your agent should do this. Complete this demo with actual calendar. Send msgs via whatsapp if possible or sms."

Saif: the main goal is that the agent is **flexible: it can be slotted in for any business**. The clinic is the
second kind of business after the pizza shop, and the test of that. The README's roadmap already names it ("one
small job outside restaurants, to find out how much of the core is really reusable"), and spec 015 says the
capability interface is a first version that "a second, different vertical is the real test of".

## Goals

1. A patient calls a made-up clinic from a web page and the agent:
   - answers questions about its doctors, their days and hours, fees, services and address, from the clinic's
     folder;
   - books an appointment in a real Google Calendar, at a free time it worked out in code;
   - finds, moves, cancels or confirms an existing booking;
   - sends the patient a WhatsApp message after each booking, move or cancellation;
   - never gives medical advice; tells an emergency to call emergency services; passes other clinical or urgent
     questions to staff as a WhatsApp message, and tells the caller someone will call back.
2. **Building blocks are code, businesses are folders.** What the clinic needs is built as general building blocks
   (capabilities). A new business that needs only existing building blocks is a new folder and no new code. A test
   proves it with a second practice (a dentist) built from the clinic's blocks.

## Non-goals (for now)

- A real phone number, or calls over WhatsApp: calls start from the web page, as today (Saif, 2027-01-02).
- SMS: Awais said WhatsApp "if possible"; it is.
- Reminders the day before that the patient answers: receiving WhatsApp messages needs a public webhook.
- Moving the pizza shop onto the new general job: it keeps working as it does. Moving it is the follow-up once
  the interface has held for two kinds of business *(my call: it keeps a working demo safe)*.
- Editing a clinic in the admin panel (PR #27 edits restaurant menus): later.
- Real patients. The constitution allows synthetic test data only, and the README says privacy rules must be
  agreed before a clinic is used with real people.

## Anti-goals

- A clinic job that is a copy of the restaurant job with clinic details written into the code. It would demo, but
  prove nothing about "any business".
- A "no code ever" workflow builder where every rule is settings: rules like "never book outside a doctor's hours"
  or "an emergency is always told to call for help" must be checked in code (constitution II).
- Anything that costs money (constitution V).

## Constraints

- Constitution: the LLM talks, code decides; tests first, no network in unit tests; free services only; no secrets
  in commits; headless layers (model, controller, jobs framework-free; heads thin).
- Free for a demo, checked 2027-01-02: the Google Calendar API has no charge at this volume; WhatsApp's Cloud API
  gives a test business number that needs no payment method and messages a few numbers added by hand.
- Saif makes the Google and Meta accounts and keys; they live in `.env` and never in the repo or on GitHub.

## Approaches considered

| | What | Trade-off |
|---|---|---|
| **A. General receptionist job + building blocks** (chosen) | One job that runs whatever capabilities a folder lists, with the rules about the whole call; the clinic adds four capabilities | More design now; the restaurant keeps its own job until moved |
| B. A clinic job, like talk-to-order | Fastest | Is the anti-goal: the next business is another copy |
| C. Everything in settings | No code per business | A workflow builder: huge, and the safety checks would be lost |

Saif agreed the line "building blocks are code, businesses are folders" ("probably, what do you recommend"; I
recommended A).

## What was decided, as decided

- WhatsApp for the messages; the call from the web page (Saif: "he just wants whatsapp for now"; I recommended
  this reading of it).
- The call is the clinic's front desk; the demo is with a made-up clinic, a test calendar, and Saif's own number as
  the patient.
- Before a booking is saved, the agent reads it back and gets a clear yes, as the restaurant does before the cart
  *(my call)*.
- A booking is found by the patient's phone number and its date *(my call)*.
- An emergency is told to call 1122, Pakistan's emergency number *(my call; the number sits in the clinic's
  folder)*.
- Clinical or urgent questions go to staff as a WhatsApp message with the caller's name, number and question *(my
  call: there is no phone line to transfer to)*.

## The shape *(my calls, for the plan to firm up)*

- A folder names its **job** and its capabilities. Pizza: talk-to-order with catalog and ordering, unchanged. The
  clinic: the general receptionist job with four capabilities:
  - **practice info**: doctors, services, fees, hours, address, from the folder;
  - **appointments**: free times, book, find, move, cancel, confirm; free times are the doctor's hours from the
    folder minus what the calendar already holds, worked out in code;
  - **messages**: sends the patient's WhatsApp message after a change, in code, never at the LLM's word;
  - **staff handover**: a WhatsApp message to the clinic's staff number.
- The calendar and WhatsApp sit behind small interfaces. Tests and the eval use in-memory stand-ins; only the
  LiveKit head talks to Google and Meta.
- Each capability names the enforced policies it checks, as today, so a folder cannot ask for a rule nobody
  checks.
- The proof of "any business": a dentist folder in the tests, built from the same capabilities, with no code
  change.

## Left to the builder

File layout, the folder's exact fields, the tool names and arguments, the slot length per service, how far ahead
bookings may be made, the WhatsApp message wording, and how the head reads the keys.
