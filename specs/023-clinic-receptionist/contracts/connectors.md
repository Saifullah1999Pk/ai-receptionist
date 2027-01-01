# Contract: connectors (spec 023)

In `order_agent/jobs/capabilities/connectors.py`, framework-free. Every method is async and never raises: a broken
connection is an `unknown` or `failed` answer. The capability waits at most `limits.answer_seconds`; no answer in time
is `unknown`.

```python
@dataclass(frozen=True)
class Answer:
    status: Literal["done", "failed", "unknown"]
    reason: str = ""          # at most 200 characters

class Calendar(Protocol):
    async def busy(self, start: datetime, end: datetime) -> list[Busy] | Answer: ...
    # every busy time in [start, end): the agent's bookings (with doctor) and the clinic's blocks (doctor_id "");
    # Busy is model/slots.py's (start, end, doctor_id): a block is not an appointment
    async def find(self, phone: str, start: datetime, end: datetime) -> list[Appointment] | Answer: ...
    # the agent's own events for that number in [start, end), not cancelled
    async def create(self, appointment: Appointment) -> tuple[Answer, str]: ...   # the new event's id when done
    async def update(self, appointment: Appointment) -> Answer: ...               # by id: time, status

class Messenger(Protocol):
    async def send(self, to: str, text: str) -> Answer: ...   # to: E.164
```

What a front-desk job is built with:

```python
@dataclass(frozen=True)
class DeskConnectors:
    calendar: Calendar
    messenger: Messenger
    staff_number: str | None   # E.164; None: nothing can be passed to staff
```

`appointments` sends the staff a note through the messenger when the calendar's answer is `unknown` (spec Story 2
scenario 6); `staff_handover` sends the patient's question.

## Stand-ins (same file)

- `MemoryCalendar(appointments=(), blocks=())`: keeps events in memory; `fail_next(status, reason)` for tests.
- `MemoryMessenger()`: records `(to, text)` and answers `done`; `fail_next(...)` for tests.
- `NoMessenger()`: answers `failed`, "WhatsApp is not set up on this server".

## Real clients (`order_agent/heads/livekit/clinic.py`)

- `GoogleCalendar(key_file, calendar_id, timezone)`: Google Calendar API v3 over aiohttp with a service-account token
  (`google.oauth2.service_account`, scope `https://www.googleapis.com/auth/calendar.events`), refreshed in a thread.
  `busy`/`find`: `events.list` with `singleEvents`, `timeMin`, `timeMax` (and `privateExtendedProperty=phone=...`
  for `find`); `create`: `events.insert`; `update`: `events.patch`. The event layout is research R7.
- `WhatsAppMessenger(token, phone_number_id)`: `POST https://graph.facebook.com/v21.0/{phone_number_id}/messages`,
  `{"messaging_product": "whatsapp", "to": <digits>, "type": "text", "text": {"body": ...}}`; 200 with a message id is
  `done`, any other answer `failed` with Meta's error message.
