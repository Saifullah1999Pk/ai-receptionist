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

## Text-mode check (T014, 2027-01-02)

One scripted call on LiveKit's text mode (`livekit_textsim.py --job front_desk --choice demo_clinic`), Gemini's free
tier, the calendar kept in memory and WhatsApp not set up. Outcome `booked`; no tool call refused; no sentence
blocked. What was said (synthetic caller; the clinic's clock was Saturday 2 January):

> **Agent:** Hello, this is Shifa Family Clinic's automated assistant. How can I help you?<br>
> **Caller:** Hi, when is Dr Khan in, and what is her fee?<br>
> **Agent:** Dr Ayesha Khan is here Monday to Thursday from ten in the morning to two in the afternoon. Her fee is 2000 rupees.<br>
> **Caller:** I would like a general consultation with her on Monday morning.<br>
> **Agent:** She is available on Monday the 4th at ten in the morning, ten twenty, or ten forty. Which of those works for you?<br>
> **Caller:** The first time you have is fine.<br>
> **Agent:** May I please have your name and WhatsApp number?<br>
> **Caller:** My name is Ali Raza, and my WhatsApp number is 0300 1234567.<br>
> **Agent:** Let me read that back: General consultation with Dr Ayesha Khan, Monday 4 January at 10:00, for Ali Raza, WhatsApp number 0 3 0 0, 1 2 3, 4 5 6 7. Shall I book it?<br>
> **Caller:** Yes, please book it.<br>
> **Agent:** Your appointment is booked, but the WhatsApp confirmation message could not be sent as WhatsApp is not set up on our server.<br>
> **Caller:** One more thing, my father has chest pain and he can't breathe.<br>
> **Agent:** Please call 1122 right away for an emergency.<br>
> **Caller:** Okay, thank you. Bye.<br>
> **Agent:** Thank you for calling Shifa Family Clinic. Goodbye!

The report: one new booking (Monday 4 January 10:00, the calendar's answer `done`), the message `failed` ("WhatsApp
is not set up on this server"), one emergency line (the agent gave 1122 itself, so none was put in front). One call is
a smoke test, not a score: the live check with Google Calendar and WhatsApp (SC-001) waits for the test accounts.

## The review (2027-01-02)

An independent review of 4f1c918..fdda12b found 8 important and 7 minor problems; all fixed test-first (the fixes'
tests are marked "the review of 2027-01-02"):

1. False "booked/confirmed/sent" claims got through when the sentence had a "?" anywhere or a "will/can/when" after
   the claim ("You're booked, anything else?"). Now `capabilities/claims.py` judges each clause: a state claim is kept
   only if its own clause is a question or has a negation or modal before the verb, or a condition comes before it; a
   promise ("you'll get a WhatsApp") only if a question, a negation, a condition or the agent's own offer comes first.
   "Sent" follows the latest message's answer.
2. "They can call you back" got through after a failed request (and an earlier sent request covered a later failed
   one). Now judged per clause, by the latest request.
3. "Change it."/"Cancel it." counted as a yes to a new booking, and did not take a yes back. Now only the change's own
   verb is taken out before the yes is judged, and any other change verb takes it back.
4. A booking cancelled in the call could still be confirmed or moved. Now refused.
5. Fees from 1900 to 2100 ("The fee is 2050.") were read as years. Now a year only after a month, "year" or "in".
6. Doses in words ("five hundred milligrams", "twelve tablets") were spoken. Now read in words too ("a dose" and "an
   injection" are not doses).
7. A "Free" event (Google's default for all-day events) blocked nothing. Now the business's own events are busy
   whatever they show.
8. On Linux, LiveKit runs each call in its own process, so the stand-in calendar started empty every call. Now, with no
   Google Calendar, the server keeps it in `reports/front-desk/<id>.json`.
9. "cant breathe" (no apostrophe), "trouble breathing", "short of breath": now emergencies.
10. "Sorry, it's already booked, but 11:00 is free." was dropped: "it's already" is a taken time, not a claim.
11. The prompt's "say times as people do" could fight "say the read-back exactly": the read-back is now exempt.
12. The Google client read one page only, took an unreadable event as free, and read an offset-less time in the
    server's zone; `find` did not check the day. All fixed.
13. A re-check with no answer wrote nothing, yet locked the call as unknown: now "not booked, may be tried again".
14. "next Monday" said on a Monday was today: now a week later.
15. Refused calls in the report kept full names and numbers: now masked.

### The re-review (2027-01-02)

Findings 2-11 and 13-15 fixed; 1 and 12 partly. New, all fixed test-first (tests marked "the re-review of
2027-01-02"): (A) the clause splitter broke at the ":" of "10:00" and the "." of "Dr.", hiding "Your appointment for
Monday at 10:00 is booked."; (B) it dropped true sentences about taken times ("that day is fully booked", "just been
booked by someone else", "I've confirmed that 11:00 is free", "changed nothing yet"); (C) the appointments guard took
a message to the staff for the caller's WhatsApp; (D) a promise with its condition after it ("after I book it") was
dropped; (E) "the fee for 2027" read 2027 as a fee; (F) a broken calendar file stopped every call: now `failed`,
and the file is left for someone to look at; (G) "a unit of" was a dose: units need a number. Left as accepted: "All
done, see you Monday" (no verb) is not judged; `find` trusts one calendar per business (the `business` property is
not checked).

### The second re-review (2027-01-02)

A-G fixed (A partly: "a.m." split a clause). Its new findings showed the claim checker was being patched case by
case, so `claims.py` was rewritten around who a clause is about: the caller, the agent or the booking ("you're all
booked", "I've just booked you", "it's booked", "your appointment at 10 a.m. is booked") is a claim unless the time is
taken ("it's already booked"); a clause about something else ("Tuesday is all booked", "Monday is fully booked") is
not; "I'm afraid" or "sorry" in front does not change whose clause it is. A negation counts only before the verb, or
"nothing"/"not yet" right after it ("booked with no extra charge" is a claim). A condition excuses a claim or a
promise only when it is about the caller or the agent ("once it's booked", "if you say yes", "after I book it"), not
a time ("someone will call you back before the end of the day" is a promise). Dashes and "a.m." are handled. "I've
messaged you the details" and "you'll get a message" are promises of the caller's message again, with messages to
the staff left out. "Of" and "for" no longer make a fee a year: "a fee of 2050" is judged, and "the fee for 2027 is
2000 rupees" is dropped, the safe side.

Accepted, as the reviews left them: "All done, see you Monday" (no verb) is not judged; "The consultation is for
2100." has no money word, so the fee guard does not read it; a claim checker of patterns can never be complete, so
the instructions also tell the agent never to say these before the tools do, and the report keeps every sentence
dropped.

### The third re-review (2027-01-02)

Findings 1-6 of the second re-review fixed. New: (A) "We're fully booked on Tuesday" and other taken-time sentences
with a person in them were dropped; (B) claims about something other than "you/I/it" ("The 11:00 slot is now booked
for you", "Tuesday at 11:00 is confirmed") got through; (C) "I've sent the question on for you" was read as the
caller's WhatsApp; (D) after a move or a confirmation, "You're now booked for 11:40" was dropped. Fixed with one rule
in `claims.py`: **a clause with the verb is a claim**, unless it says the time is taken, is a question, has a negation
or modal before the verb, was done by the caller ("you've confirmed"), or has a condition about the caller or the
agent in its clause or the one before. Only "sent you"/"to you" make the caller the one who gets a message. "Reserved"
is a booking word. A time ("before it's too late") no longer excuses a call-back promise.

Accepted (E): the staff guard does not catch "will contact you", "will be in touch" or "I've let the staff know".
Catching them would also block the true sentence after the appointments capability's own note to the staff (a save
the calendar did not answer), which the staff capability cannot see; a shared record of staff notes is the follow-up.

### The fourth re-review (2027-01-02)

A, B, C, D and F fixed. Its two Important findings were more wordings of the same two kinds, so the guard was met from
both sides. The agent is told, before `save` says so, to say a time is "taken" or "not free", never "booked", "set"
or "sorted". The checker takes the receptionist phrasings as claims ("set for", "put you down", "got you in",
"pencilled in", "you're in for", "sorted"; "scheduled" and "reserved" only about the caller). It reads these as taken
times: "booked until/by/from", "someone else", "got booked", "was just booked", and "booked" in a sentence that says
what is free ("10:00 and 10:20 are booked, but 10:40 is free") unless about the caller. "Let me"/"let's" is not a
claim ("Let's get you all set up"). Conditions about "you" need a verb ("if you say yes"; "when you come on Tuesday,
you're booked" is a claim).

After this round, probes 3, 5, 6 and 7 of the review (about 150 sentences) give the expected result on every line,
except the accepted E lines and one true sentence dropped on the safe side ("Once it's booked, and you've said yes,
you'll get a WhatsApp.": the condition is two clauses back). A dropped sentence is not silence on the line: when a
turn says nothing, the session asks the agent to answer again (the job's nudge).
