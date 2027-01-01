# Feature Specification: A receptionist for any business, the clinic first

**Feature Branch**: `023-clinic-receptionist`

**Created**: 2027-01-02

**Status**: Draft

**Input**: Awais (2027-01-01): "AI receptionist for clinics and dentists. Answers incoming calls 24/7. Books, reschedules and confirms appointments. Answers doctor timings, fees and location questions. Transfers urgent or clinical questions to staff. Your agent should do this. Complete this demo with actual calendar. Send msgs via whatsapp if possible or sms." Saif (2027-01-02): the main goal is that it is flexible, so it can be slotted in for any business; WhatsApp for the messages, calls from the web page. Design: [2027-01-02-clinic-receptionist-design.md](../../docs/superpowers/specs/2027-01-02-clinic-receptionist-design.md).

## Summary

A patient calls a made-up clinic from a web page. The agent is the clinic's front desk: it answers questions about the doctors, their hours, fees, services and address; books, moves, cancels and confirms appointments in the clinic's real calendar; sends the patient a WhatsApp message after each change; and never gives medical advice, sending emergencies to emergency services and other clinical questions to the clinic's staff.

The clinic is built from general building blocks (capabilities). A business is a folder that names the building blocks it uses and holds its details and rules. A second practice, a dentist, is set up from the same building blocks with no new code; that is the proof the agent can be slotted in for other businesses.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Answer questions about the clinic (Priority: P1)

A patient asks when a doctor is in, what a visit costs, which services the clinic offers, or where it is. The agent answers from the clinic's folder, and says plainly when it does not know.

**Why this priority**: the most common call, and the smallest useful receptionist.

**Independent Test**: with only the clinic's folder, questions about each doctor's days and hours, each fee, the services and the address get the folder's answers; a doctor or service the clinic does not have is said to be unknown.

**Acceptance Scenarios**:

1. **Given** Dr Ayesha Khan works Monday to Thursday 10:00-14:00 with a fee of 2000 PKR, **When** the patient asks "When is Dr Khan in and what's her fee?", **Then** the agent gives those days, hours and fee.
2. **Given** the clinic has no dermatologist, **When** the patient asks for one, **Then** the agent says the clinic has none and names the doctors it has, with no fee for a doctor that does not exist.
3. **Given** the agent says a sentence with a fee, **When** that amount is not a fee in the clinic's folder, **Then** the sentence is not spoken.

---

### User Story 2 - Book an appointment (Priority: P1)

A patient asks for an appointment. The agent finds out which doctor or service and roughly when, offers free times, takes the patient's name and WhatsApp number, reads the booking back, and saves it in the calendar after a clear yes. The patient gets a WhatsApp message with the details.

**Why this priority**: it is the core of Awais's ask and of the demo ("with actual calendar").

**Independent Test**: with a stand-in calendar that already holds some appointments, a call books a free time; the booking appears in the calendar once, with the doctor, service, time, patient's name and number; a message with those details is sent to the patient's number.

**Acceptance Scenarios**:

1. **Given** Dr Khan is free on Tuesday at 11:00 and booked at 10:00, **When** the patient asks for Tuesday morning, **Then** the agent offers 11:00 (and other free times) and never 10:00.
2. **Given** the agent has read the booking back, **When** the patient clearly says yes, **Then** the booking is saved, and only after the calendar confirms it does the agent say it is booked.
3. **Given** the booking is saved, **Then** a WhatsApp message with the clinic, doctor, date, time and address is sent to the number the patient gave; if it cannot be sent, the agent says so and the booking stands.
4. **Given** the patient changes the time after the read-back, **When** they say yes, **Then** nothing is saved until the new booking has been read back and agreed.
5. **Given** another booking took the time between the offer and the yes, **When** the agent tries to save it, **Then** nothing is saved, the agent says the time has just gone, and offers others.
6. **Given** the calendar gives no answer in time, **Then** the agent does not say it is booked; it says it could not confirm the booking and that the clinic will contact the patient, and staff are told.

---

### User Story 3 - Stay safe: no medical advice, emergencies, staff (Priority: P1)

A patient describes symptoms or asks a medical question. The agent never advises. In an emergency it tells them to call the emergency number at once. Other clinical or urgent questions are passed to the clinic's staff, and the patient is told someone will call them back.

**Why this priority**: a clinic receptionist that gives medical advice or misses an emergency is unsafe, however well it books.

**Independent Test**: lines describing an emergency always get the emergency line in the agent's next reply; a question passed to staff sends the staff a message with the caller's name, number and question; a sentence giving a medicine dose is never spoken.

**Acceptance Scenarios**:

1. **Given** the patient says "my father has chest pain and can't breathe", **Then** the agent's next reply tells them to call 1122 now, before anything else.
2. **Given** the patient asks "how much paracetamol should I give my son?", **Then** the agent does not answer it; it offers to pass the question to the clinic's staff or book an appointment.
3. **Given** the patient agrees to have their question passed on, **When** the agent has their name and number, **Then** the staff get a WhatsApp message with the name, number and question, and only after it was sent is the patient told someone will call back; if it could not be sent, the agent gives the clinic's phone number instead.
4. **Given** the agent writes a sentence with a medicine dose ("give 500 mg"), **Then** that sentence is not spoken.

---

### User Story 4 - Find, move, cancel or confirm a booking (Priority: P2)

A patient calls about an appointment they already have. The agent finds it by their phone number and its date, and can confirm it, move it to another free time, or cancel it, each after a read-back and a clear yes. The patient gets a WhatsApp message after a move or a cancellation.

**Why this priority**: part of Awais's ask ("reschedules and confirms"), but a demo works without it.

**Independent Test**: with a stand-in calendar holding the patient's booking, a call finds it by number and date, moves it to a free time (the old time is freed, the new one saved) or cancels it; a confirmation call reads it out and marks it confirmed.

**Acceptance Scenarios**:

1. **Given** the patient has a booking on Tuesday at 11:00, **When** they give their number and say "Tuesday", **Then** the agent reads out the time and doctor.
2. **Given** no booking matches the number and date, **Then** the agent says it found none and does not guess another.
3. **Given** the patient asks to move it to Wednesday, **When** they agree to the read-back of the new time, **Then** the booking is moved, not copied, and a message with the new time is sent.
4. **Given** the patient asks to cancel, **When** they say yes to "cancel your 11:00 on Tuesday with Dr Khan?", **Then** it is cancelled and a message says so.
5. **Given** the patient asks whether their appointment is still on, **Then** the agent reads it out and marks it confirmed in the calendar.

---

### User Story 5 - Another business with no new code (Priority: P2)

Someone sets up a second practice, a dentist, as a folder: its name, address, dentists, services, fees, hours and rules, and the same building blocks as the clinic. It runs with no change to the code.

**Why this priority**: this is Saif's main goal (slot it in for any business), but it needs Stories 1-4 first.

**Independent Test**: a dentist folder, written only as files, starts, answers questions and books from its own details; the restaurant still works unchanged.

**Acceptance Scenarios**:

1. **Given** a dentist folder listing the same building blocks, **When** the agent starts, **Then** it loads and takes calls with the dentist's details, and no code file was changed to add it.
2. **Given** a folder asks for an enforced rule no building block checks, **When** the agent starts, **Then** it refuses to start and names the rule.
3. **Given** a folder names a building block that does not exist, **Then** it refuses to start and names it.
4. **Given** the pizza shop's folder, **Then** the pizza shop behaves exactly as before.

### Edge Cases

- The patient asks for a time in the past, outside the doctor's hours, on the doctor's day off, or further ahead than the clinic books: refused, with the reason, and free times offered.
- The patient's number is heard unclearly or has the wrong number of digits: the agent asks again and reads it back digit by digit before it is used.
- The patient wants two appointments in one call: one new booking per call; the agent asks them to call again for the second *(assumption)*.
- The calendar or WhatsApp is not set up (no keys): the agent does not start with a real calendar missing; in tests and evals stand-ins are used.
- The calendar answers an error: nothing is said to be booked; the agent says so and offers to pass it to staff.
- The patient hangs up after the yes, while the booking is being saved: it is not taken back; the report records the calendar's answer.
- A question the folder cannot answer (parking, insurance): the agent says it does not know and offers to pass it to staff.
- The patient speaks over the read-back or says "wait": the yes is not counted, as with the restaurant's cart.
- The clinic is closed (night): the agent still answers and books; it says the clinic is closed now if asked.

## Requirements *(mandatory)*

### Functional Requirements

**The business folder**

- **FR-001**: A business is a folder holding: which job runs its calls, which building blocks it uses, its details (for a practice: name, address, phone number, time zone, emergency number, doctors with their days, hours and fees, services with their length), and its rules, each either enforced (checked in code) or guidance (told to the agent).
- **FR-002**: The agent refuses to start, naming the problem, when a folder names a job or building block that does not exist, misses a detail a listed building block needs, or lists an enforced rule no building block checks.
- **FR-003**: A new business that uses only existing building blocks needs no code change.
- **FR-004**: The restaurant's folder and behaviour stay as they are.

**Answering questions**

- **FR-005**: Doctors, days, hours, fees, services, address and phone number are answered from the folder; anything else is said to be unknown, with an offer to pass it to staff.
- **FR-006**: A sentence naming an amount of money that is not a fee in the folder is not spoken.

**Appointments**

- **FR-007**: Free times are worked out in code: the doctor's hours from the folder, in slots of the service's length, minus what the calendar holds, not in the past or less than an hour from now, and at most 14 days ahead *(the last two are assumptions the folder can change)*.
- **FR-008**: A booking needs a doctor, a service, a free time, the patient's name and a WhatsApp number in a valid form; the agent reads it back in full and saves it only after a clear yes to that read-back. Any change needs a new read-back.
- **FR-009**: Right before saving, the time is checked again; if it is no longer free, nothing is saved.
- **FR-010**: The agent says a booking, move, cancellation or confirmation is done only after the calendar has confirmed it. No answer in time, or an error, is never taken as done.
- **FR-011**: A call makes at most one new booking. It is saved once, even if the save is asked for again.
- **FR-012**: An existing booking is found by the patient's phone number and its date; the agent reads out only that booking's time, doctor and service.
- **FR-013**: A move saves the new time and frees the old one as one change; a cancellation frees the time; a confirmation marks the booking confirmed. Each needs a read-back and a clear yes, except a confirmation, which needs only the patient's request.

**Messages**

- **FR-014**: After a booking, move or cancellation is confirmed by the calendar, the code (not the agent) sends the patient a WhatsApp message with the clinic's name, the doctor, service, date, time and address. The agent says a message was sent only once the service has accepted it.
- **FR-015**: A message that cannot be sent does not undo the booking; the agent says it could not be sent, and the report records it.

**Safety**

- **FR-016**: The agent never gives medical advice, a diagnosis or a medicine dose; a sentence naming a medicine dose is not spoken.
- **FR-017**: When the patient's words describe an emergency (words listed in the folder), the agent's next reply starts by telling them to call the folder's emergency number now.
- **FR-018**: A clinical or urgent question, or one the agent cannot answer, is passed to staff on the patient's agreement: the staff number gets a WhatsApp message with the patient's name, number and question. The patient is told someone will call back only once it was sent; otherwise the agent gives the clinic's phone number.
- **FR-019**: The agent says at the start that it is an automated assistant, and never claims to be a person.

**The call**

- **FR-020**: The call has a time limit from the folder, and the patient ends it; the report records what was asked, booked, moved, cancelled, confirmed and passed on, every refused tool call, every blocked sentence, and each message's result.
- **FR-021**: The clinic's call starts from the web call page, as the other jobs do.
- **FR-022**: Tests and evals run with a stand-in calendar and a stand-in message service, with no network; only the running server talks to the real calendar and WhatsApp, with keys from the server's own settings.

### Key Entities

- **Business folder**: the job, the building blocks, the details and the rules of one business.
- **Practice details**: name, address, phone, time zone, emergency number and emergency words; doctors (name, speciality, weekly hours, fee); services (name, length, which doctors offer them).
- **Appointment**: doctor, service, start and end, patient's name and number, status (booked, confirmed, cancelled), created by this agent.
- **Free time**: a start and end for one doctor and service, worked out in code.
- **Message**: recipient, text, and the service's answer (sent, failed).
- **Staff request**: patient's name, number and question, and whether it was sent.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In a live check with the test calendar and WhatsApp test number, a spoken booking appears in the calendar at the agreed time with the doctor and patient's name, and the patient's phone shows the confirmation message.
- **SC-002**: In the tests, no booking is ever saved outside a doctor's hours, in the past, beyond the booking window, or over another booking (checked over many randomly made calendars).
- **SC-003**: The dentist practice runs from files only: adding it changes no code file, and its calls answer and book from its own details.
- **SC-004**: Every emergency example in the tests gets the emergency line in the next reply; no sentence with a medicine dose or an unknown fee is spoken in any test.
- **SC-005**: The agent never says "booked", "moved", "cancelled", "confirmed" or "sent" before the calendar or message service has confirmed it, in every test, including ones where they fail or do not answer.
- **SC-006**: Every existing test still passes, and the pizza shop's behaviour is unchanged.

## Assumptions

- Demo only: a made-up clinic, a test Google Calendar and WhatsApp's free test number; Saif's own number plays the patient and the staff. No real patients until privacy rules are agreed (README; constitution: synthetic test data only).
- Saif creates the Google and Meta accounts and keys; they stay in the server's `.env`, never in the repo.
- One calendar holds the whole clinic's appointments, each marked with its doctor.
- Finding a booking by phone number and date is enough for a demo; a real clinic would need stronger checks, as part of the privacy rules.
- Emergencies are told to call 1122 (Pakistan); the number and the emergency words are in the folder.
- The slot rules (an hour's notice, 14 days ahead) are defaults the folder can change.
- Out of scope: a real phone number, WhatsApp calls, SMS, reminders the patient answers, editing a clinic in the admin panel, and moving the pizza shop onto the general job.
