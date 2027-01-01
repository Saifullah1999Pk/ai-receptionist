"""The front desk's connectors (spec 023, contracts/connectors.md): a business's calendar and WhatsApp, as a
capability sees them, and stand-ins that keep everything in memory for tests, evals and a server without keys.

Every method is async and never raises: a broken connection is an ``unknown`` or ``failed`` answer. The capability
waits at most the policies' ``answer_seconds``; no answer in time is ``unknown`` (FR-010). The real clients (Google
Calendar, the WhatsApp Cloud API) are in ``heads/livekit/desk.py``.
"""

from __future__ import annotations

import asyncio
import itertools
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Literal, Protocol

from order_agent.model.slots import Busy

MAX_REASON = 200


@dataclass(frozen=True)
class Answer:
    status: Literal["done", "failed", "unknown"]
    reason: str = ""

    @classmethod
    def done(cls) -> Answer:
        return cls("done")

    @classmethod
    def failed(cls, reason: str) -> Answer:
        return cls("failed", reason[:MAX_REASON])

    @classmethod
    def unknown(cls, reason: str) -> Answer:
        return cls("unknown", reason[:MAX_REASON])


@dataclass(frozen=True)
class Appointment:
    id: str  # the calendar's id; "" before it is created
    business_id: str
    provider_id: str
    service_id: str
    start: datetime
    end: datetime
    patient_name: str
    phone: str  # +923XXXXXXXXX
    status: Literal["booked", "confirmed", "cancelled"] = "booked"

    def busy(self) -> Busy:
        return Busy(self.start, self.end, self.provider_id)

    def moved_to(self, start: datetime) -> Appointment:
        return replace(self, start=start, end=start + (self.end - self.start))

    def with_status(self, status: Literal["booked", "confirmed", "cancelled"]) -> Appointment:
        return replace(self, status=status)


class Calendar(Protocol):
    async def busy(self, start: datetime, end: datetime) -> list[Busy] | Answer:
        """Every busy time in [start, end): the agent's bookings (with their provider) and the business's own blocks."""
        ...

    async def find(self, phone: str, start: datetime, end: datetime) -> list[Appointment] | Answer:
        """The agent's own bookings for that number starting in [start, end), not cancelled."""
        ...

    async def create(self, appointment: Appointment) -> tuple[Answer, str]:
        """The new event's id when done, else ""."""
        ...

    async def update(self, appointment: Appointment) -> Answer:
        """By id: its time and status."""
        ...


class Messenger(Protocol):
    async def send(self, to: str, text: str) -> Answer: ...


@dataclass(frozen=True)
class DeskConnectors:
    calendar: Calendar
    messenger: Messenger
    staff_number: str | None = None  # +923...; None: nothing can be passed to staff


# --- stand-ins


class _Scripted:
    """What a stand-in's next call answers instead of its work: a failure, or no answer at all."""

    def __init__(self) -> None:
        self._next: list[Answer | None] = []

    def fail_next(self, status: Literal["failed", "unknown"], reason: str = "") -> None:
        self._next.append(Answer(status, reason[:MAX_REASON]))

    def hang_next(self) -> None:
        """The next call never answers (its caller's timeout decides)."""
        self._next.append(None)

    async def _scripted(self) -> Answer | None:
        if not self._next:
            return None
        answer = self._next.pop(0)
        if answer is None:
            await asyncio.Event().wait()
        return answer


class MemoryCalendar(_Scripted):
    def __init__(self, appointments: tuple[Appointment, ...] | list[Appointment] = (),
                 blocks: tuple[Busy, ...] | list[Busy] = ()) -> None:
        super().__init__()
        self._ids = (f"mem-{n}" for n in itertools.count(1))
        self.events: dict[str, Appointment] = {}
        for appointment in appointments:
            event_id = appointment.id or next(self._ids)
            self.events[event_id] = replace(appointment, id=event_id)
        self.blocks = list(blocks)

    async def busy(self, start: datetime, end: datetime) -> list[Busy] | Answer:
        if (answer := await self._scripted()) is not None:
            return answer
        booked = [a.busy() for a in self.events.values() if a.status != "cancelled"]
        return sorted((b for b in booked + self.blocks if b.start < end and start < b.end), key=lambda b: b.start)

    async def find(self, phone: str, start: datetime, end: datetime) -> list[Appointment] | Answer:
        if (answer := await self._scripted()) is not None:
            return answer
        return sorted((a for a in self.events.values() if a.phone == phone and a.status != "cancelled"
                       and start <= a.start < end), key=lambda a: a.start)

    async def create(self, appointment: Appointment) -> tuple[Answer, str]:
        if (answer := await self._scripted()) is not None:
            return answer, ""
        event_id = next(self._ids)
        self.events[event_id] = replace(appointment, id=event_id)
        return Answer.done(), event_id

    async def update(self, appointment: Appointment) -> Answer:
        if (answer := await self._scripted()) is not None:
            return answer
        if appointment.id not in self.events:
            return Answer.failed(f"there is no event {appointment.id!r}")
        self.events[appointment.id] = appointment
        return Answer.done()


class MemoryMessenger(_Scripted):
    def __init__(self) -> None:
        super().__init__()
        self.sent: list[tuple[str, str]] = []

    async def send(self, to: str, text: str) -> Answer:
        if (answer := await self._scripted()) is not None:
            return answer
        self.sent.append((to, text))
        return Answer.done()


class NoMessenger:
    async def send(self, to: str, text: str) -> Answer:
        return Answer.failed("WhatsApp is not set up on this server")
