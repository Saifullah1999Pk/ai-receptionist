"""The appointments capability (spec 023 User Stories 2 and 4): free times, a booking, and changes to a found one.

Tools (contracts/tools.md): ``free_times``, ``prepare_booking``, ``read_back``, ``save``, and for a booking made
before, ``find_booking``, ``prepare_move``, ``prepare_cancel`` and ``confirm_booking``.

A change (a new booking, a move or a cancellation) goes through the same states as an order in the ordering capability
(data-model.md "A pending change"):

- **open**: prepared and checked (FR-007, FR-008); ``read_back`` gives the exact words to say.
- **read back**: once the caller has heard them in full (``said``), a clear yes from the caller (``heard``) lets
  ``save`` run. Any new ``prepare_*`` starts again at open, with a new read-back and a new yes.
- **saving**: the time is checked again (FR-009), then the calendar is asked. ``done``: **saved**, and the caller's
  WhatsApp message is sent (FR-014). ``failed``: back to **open**, said with why. No answer in time, or ``unknown``:
  **unknown**, never retried; the caller is told it could not be confirmed and the staff get a note (FR-010).

Only free times are offered or booked; every rule is in ``model/slots.py``. A call makes at most one new booking
(FR-011). A sentence that says something is booked, moved, cancelled, confirmed or sent before the calendar or
WhatsApp said so is not spoken (SC-005).
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from typing import Any, Literal, TypeVar

from order_agent.controller.tools import ToolOutcome
from order_agent.controller.toolspecs import ToolSpec
from order_agent.jobs.capabilities.agreement import is_clear_yes, takes_back
from order_agent.jobs.capabilities.claims import promises, states
from order_agent.jobs.capabilities.connectors import Answer, Appointment, DeskConnectors
from order_agent.model.phone_numbers import local_form, masked, spoken_digits, whatsapp_number
from order_agent.model.practice import DAY_NAMES, WEEKDAYS, Practice, Provider, Service
from order_agent.model.slots import Busy, Slot, free_slots, last_bookable_day, why_not

FREE_TIMES, PREPARE_BOOKING, READ_BACK, SAVE = "free_times", "prepare_booking", "read_back", "save"
FIND_BOOKING, PREPARE_MOVE, PREPARE_CANCEL, CONFIRM_BOOKING = ("find_booking", "prepare_move", "prepare_cancel",
                                                               "confirm_booking")
ENFORCES = frozenset({"free-times-only", "read-back-first", "clear-yes", "book-once", "calendar-truth",
                      "message-truth"})
MAX_TIMES = 6  # free times given at once
LOOK_AHEAD_DAYS = 7  # a day with none: the next day with any, this far ahead at most
MAX_NAME = 80

State = Literal["open", "read_back", "saving", "saved", "unknown"]
Kind = Literal["new", "move", "cancel"]
T = TypeVar("T")

_DATE = {"type": "string", "description": "YYYY-MM-DD, or today, tomorrow or a weekday"}
_START = {"type": "string", "description": "YYYY-MM-DDTHH:MM, as free_times gave it"}
_PHONE = {"type": "string", "description": "The caller's WhatsApp number, as they said it"}
_BOOKING = {"type": "string", "description": "The booking's id from find_booking"}

INSTRUCTIONS = """Appointments:
- For a new appointment, find out the service and, if the caller minds, which {word}, and roughly when. Call \
free_times and offer at most three of its times. Never offer or accept a time free_times did not give.
- When the caller has chosen a time, ask for their name and their WhatsApp number, then call prepare_booking. If \
the number is refused, read back what you heard digit by digit and ask again.
- Then call read_back and say its words exactly, and wait. Call save only after the caller clearly says yes to the \
full read-back. If they change anything, prepare it again, call read_back again and ask again.
- Never say it is booked, moved, cancelled or confirmed until save or confirm_booking says so, and never say a \
WhatsApp message was sent unless save says it was. If save says it could not confirm, tell the caller exactly that.
- Before that, say a time is "taken" or "not free", never "booked", "set" or "sorted": such a sentence is not \
spoken.
- For an appointment made before, ask for the WhatsApp number it was booked with and its date, and call \
find_booking. Use the booking id it gives with prepare_move, prepare_cancel or confirm_booking. Read out only what \
find_booking gives.
- One new appointment per call."""


def _specs(word: str) -> tuple[ToolSpec, ...]:
    return (
        ToolSpec(name=FREE_TIMES, description=f"Free times for a service, with one {word} or any who offers it, on a day.",
                 properties={"service": {"type": "string", "description": "The service, by id or name"},
                             "provider": {"type": "string", "description": f"The {word}, by id or name; leave out for any"},
                             "date": _DATE},
                 required=["service", "date"]),
        ToolSpec(name=PREPARE_BOOKING, description="Check a new appointment before it is read back.",
                 properties={"service": {"type": "string", "description": "The service, by id or name"},
                             "provider": {"type": "string", "description": f"The {word}, by id or name"},
                             "start": _START, "name": {"type": "string", "description": "The caller's name"},
                             "phone": _PHONE},
                 required=["service", "provider", "start", "name", "phone"]),
        ToolSpec(name=READ_BACK, description="The exact words to say before asking the caller to agree.",
                 properties={}, required=[]),
        ToolSpec(name=SAVE, description="Save the prepared change, only after a clear yes to its full read-back.",
                 properties={}, required=[]),
        ToolSpec(name=FIND_BOOKING, description="The caller's appointments on a day, by the number they booked with.",
                 properties={"phone": _PHONE, "date": _DATE}, required=["phone", "date"]),
        ToolSpec(name=PREPARE_MOVE, description="Check moving a found appointment to a new time, before the read-back.",
                 properties={"booking": _BOOKING, "start": _START}, required=["booking", "start"]),
        ToolSpec(name=PREPARE_CANCEL, description="Prepare cancelling a found appointment, before the read-back.",
                 properties={"booking": _BOOKING}, required=["booking"]),
        ToolSpec(name=CONFIRM_BOOKING, description="Mark a found appointment as confirmed, when the caller asks.",
                 properties={"booking": _BOOKING}, required=["booking"]),
    )


# --- what may be said (SC-005; claims.py judges each clause)

_DONE = {
    # the ways a receptionist says it (the fourth re-review): "set for", "put you down", "got you in", "sorted"
    "booked": re.compile(r"\b(?:booked|all\s+set(?!\s+up)|(?:is|are)\s+set\s+for|put\s+you\s+down|got\s+you\s+(?:in|down)|"
                        r"pencil+ed\s+you\s+in|you'?re\s+in\s+for|(?:all\s+)?sorted)\b", re.I),
    "moved": re.compile(r"\b(?:moved|rescheduled|changed)\b", re.I),
    "cancelled": re.compile(r"\bcancell?ed\b", re.I),
    "confirmed": re.compile(r"\bconfirmed\b(?!\s+(?:that|whether|if)\b)", re.I),  # "I've confirmed that 11:00 is free"
}
# "scheduled" and "reserved" are a booking only about the caller ("a provider is scheduled on Tuesdays" is not)
_BOOKED_IF_CALLER = re.compile(r"\b(?:scheduled|reserved)\b", re.I)
# The caller's WhatsApp message; a message to the staff is staff_handover's (the re-review of 2027-01-02)
_SENT = re.compile(r"\b(?:sent|messaged|texted|on\s+its\s+way)\b", re.I)
# the caller as the one who gets it: "sent you", "to you", "your WhatsApp"; not "for you" (the third re-review)
_MESSAGE = re.compile(r"\bwhats\s*app\b|\bconfirmation\b|\b(?:sent|messaged|texted)\s+you\b|\bto\s+you\b|"
                      r"\byour\s+(?:phone|number)\b", re.I)
_WILL_GET = re.compile(r"\b(?:get|receive|expect)\b[^,;?!]*\b(?:whats\s*app|confirmation|message|text)\b", re.I)
_TO_STAFF = re.compile(r"\b(?:staff|team|reception|colleagues?)\b", re.I)
# The verb of the change, as the caller says yes to it ("Yes, cancel it."): taken out before the yes is judged, for
# that change only ("Yes, cancel it." to a new booking is no yes; the review of 2027-01-02)
_OBJECT = r"(?:\s+(?:it|that|this|them|the\s+appointment|my\s+appointment))?"
_AGREE_TO = {kind: re.compile(rf"\b(?:please\s+)?(?:{verbs}|do\s+it|go\s+ahead){_OBJECT}\b", re.I) for kind, verbs in
             (("new", "book"), ("move", "move|change|reschedule"), ("cancel", "cancel"))}


_CHANGE_WORDS = re.compile(r"\b(?:book|move|change|reschedule|cancel)\b", re.I)  # another change, not this one


def _agreeing(kind: str, text: str) -> str:
    return _AGREE_TO[kind].sub("", text)


@dataclass
class Change:
    kind: Kind
    after: Appointment  # as it would be
    before: Appointment | None = None  # the found appointment it changes
    text: str = ""  # the read-back
    heard: bool = False
    yes: bool = False


@dataclass
class Record:
    kind: str  # new, move, cancel, confirm
    appointment: Appointment
    answer: Answer
    message: Answer | None = None
    extra: dict = field(default_factory=dict)


class AppointmentsCapability:
    name = "appointments"
    enforces = ENFORCES
    slow_tools = frozenset({FREE_TIMES, SAVE, FIND_BOOKING, CONFIRM_BOOKING, PREPARE_BOOKING, PREPARE_MOVE})

    def __init__(self, practice: Practice, business_id: str, connectors: DeskConnectors, answer_seconds: float,
                 clock: Callable[[], datetime]) -> None:
        self.practice = practice
        self.business_id = business_id
        self.calendar = connectors.calendar
        self.messenger = connectors.messenger
        self.staff_number = connectors.staff_number
        self.answer_seconds = answer_seconds
        self._clock = clock
        self._specs = _specs(practice.provider_word)
        self.state: State = "open"
        self.change: Change | None = None
        self.read_back_text = ""
        self._said_since = ""
        self.found: dict[str, Appointment] = {}
        self.records: list[Record] = []
        self.staff_notes: list[Answer] = []
        self._new_saved = False
        self._claims_true: set[str] = set()

    # --- words and tools

    def instructions(self) -> str:
        return INSTRUCTIONS.format(word=self.practice.provider_word)

    def tool_specs(self) -> tuple[ToolSpec, ...]:
        return self._specs

    async def dispatch(self, tool: str, arguments: Mapping | None) -> ToolOutcome:
        arguments = arguments or {}
        handlers: dict[str, Callable[[Mapping], Awaitable[ToolOutcome]]] = {
            FREE_TIMES: self._free_times, PREPARE_BOOKING: self._prepare_booking, READ_BACK: self._read_back,
            SAVE: self._save, FIND_BOOKING: self._find_booking, PREPARE_MOVE: self._prepare_move,
            PREPARE_CANCEL: self._prepare_cancel, CONFIRM_BOOKING: self._confirm,
        }
        handler = handlers.get(tool)
        if handler is None:
            return ToolOutcome(False, f"{tool} is not an {self.name} tool.")
        return await handler(arguments)

    # --- helpers

    def _now(self) -> datetime:
        return self._clock().astimezone(self.practice.zone)

    async def _ask(self, call: Awaitable[T]) -> T | Answer:
        """The connector's answer, or ``unknown`` if none came in time."""
        try:
            return await asyncio.wait_for(call, self.answer_seconds)
        except (asyncio.TimeoutError, TimeoutError):
            return Answer.unknown(f"no answer in {self.answer_seconds:g} seconds")
        except Exception as exc:  # a connector must not raise; if one does, it answered nothing
            return Answer.unknown(f"the connection broke ({type(exc).__name__})")

    def day_text(self, moment: datetime | date) -> str:
        return f"{DAY_NAMES[WEEKDAYS[moment.weekday()]]} {moment.day} {moment:%B}"

    def describe(self, appointment: Appointment) -> str:
        provider = self.practice.provider(appointment.provider_id)
        service = self.practice.service(appointment.service_id)
        local = appointment.start.astimezone(self.practice.zone)
        return (f"{service.name if service else appointment.service_id} with "
                f"{provider.name if provider else appointment.provider_id}, {self.day_text(local)} at {local:%H:%M}")

    def _day(self, text: Any) -> date | None:
        if not isinstance(text, str):
            return None
        today, said = self._now().date(), text.strip().lower()
        if said == "today":
            return today
        if said == "tomorrow":
            return today + timedelta(days=1)
        if said in ("day after tomorrow", "the day after tomorrow"):
            return today + timedelta(days=2)
        for index, day in enumerate(WEEKDAYS):
            name = DAY_NAMES[day].lower()
            if said in (day, name, f"this {name}", f"next {name}"):
                ahead = (index - today.weekday()) % 7
                return today + timedelta(days=ahead or (7 if said.startswith("next") else 0))
        try:
            return date.fromisoformat(said)
        except ValueError:
            return None

    def _start(self, text: Any) -> datetime | None:
        if not isinstance(text, str):
            return None
        try:
            moment = datetime.fromisoformat(text.strip().replace(" ", "T"))
        except ValueError:
            return None
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=self.practice.zone)
        return moment.astimezone(self.practice.zone)

    def _service(self, key: Any) -> Service | ToolOutcome:
        found = self.practice.service(key) if isinstance(key, str) and key.strip() else None
        if found is not None:
            return found
        names = ", ".join(f"{s.name} (id {s.id})" for s in self.practice.services)
        return ToolOutcome(False, f"There is no service {key!r} at {self.practice.name}. The services are: {names}.")

    def _provider(self, key: Any) -> Provider | ToolOutcome:
        found = self.practice.provider(key) if isinstance(key, str) and key.strip() else None
        if found is not None:
            return found
        names = ", ".join(f"{p.name} (id {p.id})" for p in self.practice.providers)
        return ToolOutcome(False, f"There is no {self.practice.provider_word} {key!r} at {self.practice.name}. They "
                                  f"are: {names}.")

    async def _busy(self, day: date) -> list[Busy] | Answer:
        start = datetime.combine(day, datetime.min.time(), self.practice.zone)
        return await self._ask(self.calendar.busy(start, start + timedelta(days=1)))

    def _finished(self) -> ToolOutcome | None:
        if self.state == "saving":
            return ToolOutcome(False, "The change is being saved; wait for the calendar's answer.")
        if self.state == "unknown":
            return ToolOutcome(False, "The last change could not be confirmed and is not tried again; the staff will "
                                      "contact the caller. Tell them so.")
        return None

    # --- free times

    async def _free_times(self, arguments: Mapping) -> ToolOutcome:
        service = self._service(arguments.get("service"))
        if isinstance(service, ToolOutcome):
            return service
        if arguments.get("provider"):
            provider = self._provider(arguments.get("provider"))
            if isinstance(provider, ToolOutcome):
                return provider
            if provider.id not in service.providers:
                names = ", ".join(self.practice.provider(p).name for p in service.providers)
                return ToolOutcome(False, f"{provider.name} does not do {service.name}; it is done by {names}.")
            providers = [provider.id]
        else:
            providers = list(service.providers)
        day = self._day(arguments.get("date"))
        if day is None:
            return ToolOutcome(False, f"{arguments.get('date')!r} is not a date like 2027-01-05, today, tomorrow or a "
                                      "weekday.")
        now, last = self._now(), last_bookable_day(self.practice, self._clock())
        if day > last:
            return ToolOutcome(False, f"Bookings can be made up to {self.practice.booking.days_ahead} days ahead, until "
                                      f"{self.day_text(last)}.")
        first_day = day
        while day <= min(last, first_day + timedelta(days=LOOK_AHEAD_DAYS)):
            busy = await self._busy(day)
            if isinstance(busy, Answer):
                return ToolOutcome(False, "The calendar did not answer, so you cannot see the free times right now. Say "
                                          "so, and offer to pass the request to the staff.")
            slots = [s for p in providers for s in free_slots(self.practice, p, service.id, day, busy, now)]
            if slots:
                text = self._times_text(service, sorted(slots, key=lambda s: (s.start, s.provider_id)))
                if day != first_day:
                    text = f"There are none on {self.day_text(first_day)}. The next day with free times: {text}"
                return ToolOutcome(True, text)
            day += timedelta(days=1)
        return ToolOutcome(True, f"There are no free times for {service.name} from {self.day_text(first_day)} to "
                                 f"{self.day_text(day - timedelta(days=1))}. Offer another service or "
                                 f"{self.practice.provider_word}, or to pass the request to the staff.")

    def _times_text(self, service: Service, slots: list[Slot]) -> str:
        by_provider: dict[str, list[Slot]] = {}
        for slot in slots:
            by_provider.setdefault(slot.provider_id, []).append(slot)
        parts = []
        for provider_id, found in by_provider.items():
            times = ", ".join(f"{s.start:%H:%M} (start {s.start:%Y-%m-%dT%H:%M})" for s in found[:MAX_TIMES])
            parts.append(f"with {self.practice.provider(provider_id).name} (id {provider_id}): {times}")
        return (f"Free times for {service.name} ({service.minutes} minutes) on {self.day_text(slots[0].start)}, "
                + "; ".join(parts) + ". Offer at most three.")

    # --- a new booking

    async def _prepare_booking(self, arguments: Mapping) -> ToolOutcome:
        if (finished := self._finished()) is not None:
            return finished
        if self._new_saved:
            return ToolOutcome(False, "This call has already booked one new appointment: one new appointment per call. "
                                      "Ask the caller to call again for another.")
        service = self._service(arguments.get("service"))
        if isinstance(service, ToolOutcome):
            return service
        provider = self._provider(arguments.get("provider"))
        if isinstance(provider, ToolOutcome):
            return provider
        start = self._start(arguments.get("start"))
        if start is None:
            return ToolOutcome(False, "start must be a time as free_times gave it, YYYY-MM-DDTHH:MM.")
        name = arguments.get("name")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > MAX_NAME:
            return ToolOutcome(False, "prepare_booking needs the caller's name; ask for it.")
        phone = whatsapp_number(str(arguments.get("phone") or ""))
        if phone is None:
            return ToolOutcome(False, f"{arguments.get('phone')!r} is not a Pakistani mobile number. Read back what you "
                                      "heard digit by digit and ask again.")
        reason = why_not(self.practice, provider.id, service.id, start, [], self._clock())
        if reason is None:
            busy = await self._busy(start.date())
            if isinstance(busy, Answer):
                return ToolOutcome(False, "The calendar did not answer, so the time cannot be checked right now. Say so, "
                                          "and offer to pass the request to the staff.")
            reason = why_not(self.practice, provider.id, service.id, start, busy, self._clock())
        if reason is not None:
            return ToolOutcome(False, f"{reason} Nothing is prepared; use free_times for the times that are free.")
        after = Appointment(id="", business_id=self.business_id, provider_id=provider.id, service_id=service.id,
                            start=start, end=start + timedelta(minutes=service.minutes), patient_name=name.strip(),
                            phone=phone)
        self._prepare(Change("new", after))
        return ToolOutcome(True, f"Prepared: {self.describe(after)}, for {after.patient_name}. Now call read_back.")

    def _prepare(self, change: Change) -> None:
        self.change, self.state = change, "open"
        self.read_back_text, self._said_since = "", ""

    # --- the read-back and the yes

    async def _read_back(self, arguments: Mapping) -> ToolOutcome:
        if (finished := self._finished()) is not None:
            return finished
        change = self.change
        if change is None or self.state == "saved":
            return ToolOutcome(False, "Nothing is prepared to read back.")
        if change.kind == "new":
            text = (f"Let me read that back: {self.describe(change.after)}, for {change.after.patient_name}, WhatsApp "
                    f"number {spoken_digits(change.after.phone)}. Shall I book it?")
        elif change.kind == "move":
            local = change.after.start.astimezone(self.practice.zone)
            text = (f"Let me read that back: your {self.describe(change.before)} moves to {self.day_text(local)} at "
                    f"{local:%H:%M}. Shall I move it?")
        else:
            text = f"Let me read that back: I will cancel your {self.describe(change.before)}. Shall I cancel it?"
        change.text, change.heard, change.yes = text, False, False
        self.read_back_text, self._said_since, self.state = text, "", "read_back"
        return ToolOutcome(True, f'Say exactly: "{text}" Then wait for the caller\'s answer.')

    def _key_parts(self, change: Change) -> list[str]:
        local = change.after.start.astimezone(self.practice.zone)
        provider = self.practice.provider(change.after.provider_id)
        parts = [provider.name if provider else change.after.provider_id, f"{local.day} {local:%B}", f"{local:%H:%M}"]
        return parts

    def _heard_in_full(self, change: Change) -> bool:
        said = self._said_since.lower()
        if not all(part.lower() in said for part in self._key_parts(change)):
            return False
        if change.kind == "new":
            digits = re.sub(r"\D", "", self._said_since)
            return local_form(change.after.phone).replace(" ", "") in digits
        return True

    def said(self, text: str) -> None:
        change = self.change
        if change is None or self.state != "read_back" or change.heard:
            return
        self._said_since += " " + text
        change.heard = self._heard_in_full(change)

    def heard(self, text: str) -> None:
        change = self.change
        if change is None or self.state != "read_back" or not change.heard:
            return
        words = _agreeing(change.kind, text)
        if change.yes:
            if takes_back(words) or _CHANGE_WORDS.search(words):
                change.yes = False
            return
        change.yes = is_clear_yes(words) and not _CHANGE_WORDS.search(words)

    # --- saving

    async def _save(self, arguments: Mapping) -> ToolOutcome:
        if (finished := self._finished()) is not None:
            return finished
        change = self.change
        if change is None or self.state == "saved":
            return ToolOutcome(False, "Nothing is prepared to save.")
        if self.state != "read_back" or not change.heard:
            return ToolOutcome(False, "Not saved: call read_back and say its words exactly first, then ask the caller.")
        if not change.yes:
            return ToolOutcome(False, "Not saved: the caller has not clearly said yes to the read-back. Ask them.")
        if change.kind == "new" and self._new_saved:
            return ToolOutcome(False, "This call has already booked one new appointment.")
        self.state = "saving"
        try:
            return await self._save_change(change)
        finally:
            if self.state == "saving":
                self.state = "open"

    async def _save_change(self, change: Change) -> ToolOutcome:
        if change.kind in ("new", "move"):
            busy = await self._busy(change.after.start.astimezone(self.practice.zone).date())
            if isinstance(busy, Answer):  # nothing was written: the caller may try again (the review of 2027-01-02)
                change.yes = False
                verb = {"new": "booked", "move": "moved"}[change.kind]
                return ToolOutcome(False, f"The calendar did not answer when the time was checked again, so it is not "
                                          f"{verb}. Tell the caller; offer to try again (read back and ask again), or to "
                                          "pass it to the staff.")
            if change.before is not None:  # its own time is not in the way of a move
                busy = [b for b in busy if b != change.before.busy()]
            reason = why_not(self.practice, change.after.provider_id, change.after.service_id, change.after.start, busy,
                             self._clock())
            if reason is not None:
                change.yes = False
                return ToolOutcome(False, f"Not saved: that time has just gone ({reason}) Say sorry, and offer other "
                                          "times from free_times.")
        if change.kind == "new":
            answer, event_id = await self._create(change.after)
            saved = change.after if answer.status != "done" else replace(change.after, id=event_id)
        else:
            saved = change.after
            answer = await self._update(saved)
        if answer.status == "unknown":
            return await self._unconfirmed(change, answer)
        if answer.status == "failed":
            change.yes = False
            self.records.append(Record(change.kind, change.after, answer))
            verb = {"new": "booked", "move": "moved", "cancel": "cancelled"}[change.kind]
            return ToolOutcome(False, f"The calendar said no ({answer.reason}), so it is not {verb}. Tell the caller, and "
                                      "offer to try another time or to pass it to the staff.")
        self.state = "saved"
        if change.kind == "new":
            self._new_saved = True
        self._claims_true.add({"new": "booked", "move": "moved", "cancel": "cancelled"}[change.kind])
        if change.kind == "move":
            self._claims_true.add("booked")  # "You're now booked for 11:40" is true after a move
        if change.before is not None:
            self.found[saved.id] = saved
        message = await self._message(change.kind, saved)
        self.records.append(Record(change.kind, saved, answer, message))
        done = {"new": "Booked", "move": "Moved", "cancel": "Cancelled"}[change.kind]
        text = f"{done} in the calendar: {self.describe(saved)}."
        if message.status == "done":
            text += " A WhatsApp message was sent to the caller."
        else:
            text += f" The WhatsApp message could not be sent ({message.reason}): tell the caller."
        return ToolOutcome(True, text)

    async def _create(self, appointment: Appointment) -> tuple[Answer, str]:
        result = await self._ask(self.calendar.create(appointment))
        return (result, "") if isinstance(result, Answer) else result

    async def _update(self, appointment: Appointment) -> Answer:
        return await self._ask(self.calendar.update(appointment))

    async def _unconfirmed(self, change: Change, answer: Answer) -> ToolOutcome:
        """No answer while saving: never said as done and never tried again; the staff are told (Story 2 scenario 6)."""
        self.state = "unknown"
        self.records.append(Record(change.kind, change.after, Answer.unknown(answer.reason or "no answer")))
        if self.staff_number:
            what = {"new": "booking", "move": "move", "cancel": "cancellation"}[change.kind]
            note = (f"{self.practice.name}: a {what} could not be confirmed by the calendar ({answer.reason}). Please "
                    f"check and contact {change.after.patient_name} on {local_form(change.after.phone)}: "
                    f"{self.describe(change.after)}. It is not confirmed.")
            self.staff_notes.append(await self._ask(self.messenger.send(self.staff_number, note)))
        return ToolOutcome(False, "The calendar did not answer, so I could not confirm it. Tell the caller it is not "
                                  f"confirmed and that {self.practice.name} will contact them.")

    async def _message(self, kind: str, appointment: Appointment) -> Answer:
        practice = self.practice
        opening = {"new": "Your appointment is booked", "move": "Your appointment has moved",
                   "cancel": "Your appointment is cancelled"}[kind]
        text = f"{practice.name}: {opening}: {self.describe(appointment)}."
        if kind != "cancel":
            text += f" Address: {practice.address}."
        text += f" Questions: {practice.phone}."
        return await self._ask(self.messenger.send(appointment.phone, text))

    # --- a booking made before (User Story 4)

    async def _find_booking(self, arguments: Mapping) -> ToolOutcome:
        phone = whatsapp_number(str(arguments.get("phone") or ""))
        if phone is None:
            return ToolOutcome(False, f"{arguments.get('phone')!r} is not a Pakistani mobile number. Read back what you "
                                      "heard digit by digit and ask again.")
        day = self._day(arguments.get("date"))
        if day is None:
            return ToolOutcome(False, f"{arguments.get('date')!r} is not a date like 2027-01-05, today, tomorrow or a "
                                      "weekday.")
        start = datetime.combine(day, datetime.min.time(), self.practice.zone)
        found = await self._ask(self.calendar.find(phone, start, start + timedelta(days=1)))
        if isinstance(found, Answer):
            return ToolOutcome(False, "The calendar did not answer, so the appointment cannot be looked up right now. Say "
                                      "so, and offer to pass the request to the staff.")
        if not found:
            return ToolOutcome(True, f"There is no appointment for {local_form(phone)} on {self.day_text(day)}. Say so "
                                     "plainly; never guess another. The caller may have booked with another number or "
                                     "on another day.")
        for appointment in found:
            self.found[appointment.id] = appointment
        return ToolOutcome(True, " ".join(f"Booking {a.id}: {self.describe(a)} ({a.status})." for a in found)
                           + " Read out only this; use the booking id for any change.")

    def _found(self, arguments: Mapping) -> Appointment | ToolOutcome:
        found = self.found.get(str(arguments.get("booking") or "").strip())
        if found is None:
            return ToolOutcome(False, "That is not a booking find_booking gave in this call. Use find_booking with the "
                                      "caller's number and the date first.")
        if found.status == "cancelled":
            return ToolOutcome(False, "That booking was cancelled in this call; it cannot be changed or confirmed. A new "
                                      "appointment needs free_times and prepare_booking.")
        return found

    async def _prepare_move(self, arguments: Mapping) -> ToolOutcome:
        if (finished := self._finished()) is not None:
            return finished
        before = self._found(arguments)
        if isinstance(before, ToolOutcome):
            return before
        start = self._start(arguments.get("start"))
        if start is None:
            return ToolOutcome(False, "start must be a time as free_times gave it, YYYY-MM-DDTHH:MM.")
        busy = await self._busy(start.date())
        if isinstance(busy, Answer):
            return ToolOutcome(False, "The calendar did not answer, so the time cannot be checked right now. Say so, and "
                                      "offer to pass the request to the staff.")
        busy = [b for b in busy if b != before.busy()]
        reason = why_not(self.practice, before.provider_id, before.service_id, start, busy, self._clock())
        if reason is not None:
            return ToolOutcome(False, f"{reason} Nothing is prepared; use free_times for the times that are free.")
        after = before.moved_to(start)
        self._prepare(Change("move", after, before))
        return ToolOutcome(True, f"Prepared: {self.describe(before)} moves to {self.describe(after)}. Now call "
                                 "read_back.")

    async def _prepare_cancel(self, arguments: Mapping) -> ToolOutcome:
        if (finished := self._finished()) is not None:
            return finished
        before = self._found(arguments)
        if isinstance(before, ToolOutcome):
            return before
        self._prepare(Change("cancel", before.with_status("cancelled"), before))
        return ToolOutcome(True, f"Prepared: cancelling {self.describe(before)}. Now call read_back.")

    async def _confirm(self, arguments: Mapping) -> ToolOutcome:
        if self.state == "saving":
            return ToolOutcome(False, "A change is being saved; wait for the calendar's answer.")
        before = self._found(arguments)
        if isinstance(before, ToolOutcome):
            return before
        confirmed = before.with_status("confirmed")
        answer = await self._update(confirmed)
        self.records.append(Record("confirm", confirmed, answer))
        if answer.status != "done":
            return ToolOutcome(False, f"The calendar did not confirm it ({answer.reason}), so I could not confirm it. "
                                      "Tell the caller, and offer to pass it to the staff.")
        self.found[confirmed.id] = confirmed
        self._claims_true |= {"confirmed", "booked"}  # "You're all set for 11:00" is true once it is confirmed
        return ToolOutcome(True, f"Marked confirmed in the calendar: {self.describe(confirmed)}. Tell the caller.")

    # --- the job's questions (registry.py)

    def _message_sent(self) -> bool:
        """The latest message's answer was "sent" (a later failed one is not covered by an earlier one)."""
        messages = [r.message for r in self.records if r.message is not None]
        return bool(messages) and messages[-1].status == "done"

    def check_sentence(self, sentence: str) -> str | None:
        for claim, verb in _DONE.items():
            if claim not in self._claims_true and states(sentence, verb):
                return f"says {claim} before the calendar said so"
        if "booked" not in self._claims_true and states(sentence, _BOOKED_IF_CALLER, about_caller=True):
            return "says booked before the calendar said so"
        if not self._message_sent() and (states(sentence, _SENT, near=_MESSAGE, unless=_TO_STAFF)
                                         or promises(sentence, _WILL_GET, unless=_TO_STAFF)):
            return "says a WhatsApp message was sent before WhatsApp accepted it"
        return None

    def busy_reason(self) -> str | None:
        return "a change is being saved; wait for the calendar's answer." if self.state == "saving" else None

    def outcome(self) -> str | None:
        if any(r.answer.status == "unknown" and r.kind != "confirm" for r in self.records):
            return "unconfirmed"
        done = [r for r in self.records if r.answer.status == "done"]
        if any(r.kind == "new" for r in done):
            return "booked"
        return "changed" if done else None

    def report_part(self) -> dict:
        def one(record: Record) -> dict:
            return {"kind": record.kind, "what": self.describe(record.appointment), "id": record.appointment.id,
                    "phone": masked(record.appointment.phone),
                    "answer": {"status": record.answer.status, "reason": record.answer.reason}}

        messages = [{"kind": r.kind, "to": masked(r.appointment.phone),
                     "answer": {"status": r.message.status, "reason": r.message.reason}}
                    for r in self.records if r.message is not None]
        return {"changes": [one(r) for r in self.records], "messages": messages,
                "staff_notes": [{"status": a.status, "reason": a.reason} for a in self.staff_notes]}

    def result_lines(self) -> list[str]:
        lines = []
        for record in self.records:
            label = {"new": "Booked", "move": "Moved", "cancel": "Cancelled", "confirm": "Confirmed"}[record.kind]
            if record.answer.status != "done":
                label = f"Not {label.lower()} ({record.answer.status})"
            lines.append(f"{label}: {self.describe(record.appointment)}")
            if record.message is not None:
                lines.append("WhatsApp message: " + ("sent" if record.message.status == "done" else "not sent"))
        return lines
