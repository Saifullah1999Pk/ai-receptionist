# Contract: the agent's tools (spec 023)

Every tool call is checked in code; a refusal says why and what to try instead (constitution II).

| Capability | Tool | Arguments | Does |
|---|---|---|---|
| `practice_info` | `practice_info` | `query` | A doctor (days, hours, fee, speciality), a service (length, fee, doctors), `hours`, `address`, `phone`, `doctors`, `services`, or "not known here" |
| `appointments` | `free_times` | `service`, `provider` (optional), `date` (`YYYY-MM-DD`, or `today`/`tomorrow`/a weekday) | Up to 6 free times that day, or the next days with any, or why none |
| | `prepare_booking` | `service`, `provider`, `start` (`YYYY-MM-DDTHH:MM`), `name`, `phone` | Checks everything (FR-008); the pending new booking |
| | `find_booking` | `phone`, `date` | This agent's bookings for that number that day: id, doctor, service, time |
| | `prepare_move` | `booking`, `start` | The pending move of a found booking |
| | `prepare_cancel` | `booking` | The pending cancellation of a found booking |
| | `read_back` | none | The exact words to say for the pending change |
| | `save` | none | Saves the pending change after a clear yes to its read-back; answers `saved`, `failed` with why, or `unknown` |
| | `confirm_booking` | `booking` | Marks a found booking confirmed (no yes needed) |
| `staff_handover` | `pass_to_staff` | `name`, `phone`, `question` | Sends the staff a WhatsApp message; answers `sent` or `failed` |
| job | `end_call` | `reason` | Only after the patient's goodbye and the closing line |

`care_safety` has no tools: it listens (`heard`) and guards what is said.

## Refusals (examples, exact wording in the code)

- `save` before `read_back`, or before the read-back was heard in full, or without a clear yes after it.
- A time that is not free: the reason from `model/slots.py` ("Dr Khan does not work on Fridays", "11:00 is booked",
  "that is in the past", "bookings open up to 14 days ahead").
- A second new booking in one call.
- A phone number that is not a Pakistani mobile number: "read it back digit by digit and ask again".
- A `booking` id that `find_booking` did not return in this call.
