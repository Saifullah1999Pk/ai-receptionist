"""Free appointment times, worked out in code (spec 023 FR-007, FR-009; data-model.md "Slot").

A time is free for a provider and a service when the provider offers the service, it lies inside one of the provider's
hours that day, starts on the service's length counted from the start of those hours, overlaps nothing busy for that
provider (a busy time with no provider is the business's own block, for everybody), starts at least the notice after now,
and falls on a day at most ``days_ahead`` after today. Everything is in the practice's time zone, whatever the
server's clock is in.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from order_agent.model.practice import DAY_NAMES, WEEKDAYS, Practice


@dataclass(frozen=True)
class Busy:
    start: datetime
    end: datetime
    provider_id: str  # "": the business's own block, busy for every provider


@dataclass(frozen=True)
class Slot:
    provider_id: str
    service_id: str
    start: datetime
    end: datetime


def last_bookable_day(practice: Practice, now: datetime) -> date:
    return now.astimezone(practice.zone).date() + timedelta(days=practice.booking.days_ahead)


def _clashes(start: datetime, end: datetime, provider_id: str, busy: Iterable[Busy]) -> bool:
    return any(b.provider_id in ("", provider_id) and b.start < end and start < b.end for b in busy)


def _starts(practice: Practice, provider_id: str, minutes: int, day: date) -> list[tuple[datetime, datetime]]:
    found = []
    step = timedelta(minutes=minutes)
    for start, end in practice.working_hours(provider_id, day):
        moment = start
        while moment + step <= end:
            found.append((moment, moment + step))
            moment += step
    return found


def free_slots(practice: Practice, provider_id: str, service_id: str, day: date, busy: Iterable[Busy],
               now: datetime) -> list[Slot]:
    """Every free time that day for the provider and service, earliest first."""
    provider, service = practice.provider(provider_id), practice.service(service_id)
    if provider is None or service is None or provider.id not in service.providers:
        return []
    if day > last_bookable_day(practice, now):
        return []
    busy = list(busy)
    earliest = now + timedelta(minutes=practice.booking.notice_minutes)
    return [Slot(provider.id, service.id, start, end) for start, end in _starts(practice, provider.id, service.minutes, day)
            if start >= earliest and not _clashes(start, end, provider.id, busy)]


def _hours_text(practice: Practice, provider_id: str, day: date) -> str:
    return ", ".join(f"{s:%H:%M}-{e:%H:%M}" for s, e in practice.provider(provider_id).hours.get(WEEKDAYS[day.weekday()], ()))


def why_not(practice: Practice, provider_id: str, service_id: str, start: datetime, busy: Iterable[Busy],
            now: datetime) -> str | None:
    """None if the time may be booked; else the plain reason it may not, for the agent to tell the patient."""
    provider, service = practice.provider(provider_id), practice.service(service_id)
    if provider is None:
        return f"There is no {practice.provider_word} {provider_id!r} at {practice.name}."
    if service is None:
        return f"There is no service {service_id!r} at {practice.name}."
    if provider.id not in service.providers:
        names = ", ".join(practice.provider(d).name for d in service.providers)
        return f"{provider.name} does not do {service.name}; it is done by {names}."
    local = start.astimezone(practice.zone)
    day, weekday = local.date(), DAY_NAMES[WEEKDAYS[local.weekday()]]
    if start < now:
        return "That time has passed."
    last = last_bookable_day(practice, now)
    if day > last:
        return (f"Bookings can be made up to {practice.booking.days_ahead} days ahead, until {DAY_NAMES[WEEKDAYS[last.weekday()]]} "
                f"{last.day} {last:%B}.")
    if not practice.working_hours(provider.id, day):
        return f"{provider.name} does not work on {weekday}s."
    end = local + timedelta(minutes=service.minutes)
    if not any(s <= local and end <= e for s, e in practice.working_hours(provider.id, day)):
        return f"{provider.name} works {_hours_text(practice, provider.id, day)} on {weekday}s; {local:%H:%M} is outside that."
    if (local, end) not in _starts(practice, provider.id, service.minutes, day):
        return (f"{local:%H:%M} is not one of the start times for {service.name} (every {service.minutes} minutes from the "
                "start of the provider's hours); use free_times.")
    if start < now + timedelta(minutes=practice.booking.notice_minutes):
        return f"Bookings need {practice.booking.notice_minutes} minutes' notice."
    if _clashes(local, end, provider.id, busy):
        return f"{local:%H:%M} is already booked."
    return None
