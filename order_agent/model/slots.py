"""Free appointment times, worked out in code (spec 023 FR-007, FR-009; data-model.md "Slot").

A time is free for a doctor and a service when the doctor offers the service, it lies inside one of the doctor's
hours that day, starts on the service's length counted from the start of those hours, overlaps nothing busy for that
doctor (a busy time with no doctor is the clinic's own block, for everybody), starts at least the notice after now,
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
    doctor_id: str  # "": the clinic's own block, busy for every doctor


@dataclass(frozen=True)
class Slot:
    doctor_id: str
    service_id: str
    start: datetime
    end: datetime


def last_bookable_day(practice: Practice, now: datetime) -> date:
    return now.astimezone(practice.zone).date() + timedelta(days=practice.booking.days_ahead)


def _clashes(start: datetime, end: datetime, doctor_id: str, busy: Iterable[Busy]) -> bool:
    return any(b.doctor_id in ("", doctor_id) and b.start < end and start < b.end for b in busy)


def _starts(practice: Practice, doctor_id: str, minutes: int, day: date) -> list[tuple[datetime, datetime]]:
    found = []
    step = timedelta(minutes=minutes)
    for start, end in practice.working_hours(doctor_id, day):
        moment = start
        while moment + step <= end:
            found.append((moment, moment + step))
            moment += step
    return found


def free_slots(practice: Practice, doctor_id: str, service_id: str, day: date, busy: Iterable[Busy],
               now: datetime) -> list[Slot]:
    """Every free time that day for the doctor and service, earliest first."""
    doctor, service = practice.doctor(doctor_id), practice.service(service_id)
    if doctor is None or service is None or doctor.id not in service.doctors:
        return []
    if day > last_bookable_day(practice, now):
        return []
    busy = list(busy)
    earliest = now + timedelta(minutes=practice.booking.notice_minutes)
    return [Slot(doctor.id, service.id, start, end) for start, end in _starts(practice, doctor.id, service.minutes, day)
            if start >= earliest and not _clashes(start, end, doctor.id, busy)]


def _hours_text(practice: Practice, doctor_id: str, day: date) -> str:
    return ", ".join(f"{s:%H:%M}-{e:%H:%M}" for s, e in practice.doctor(doctor_id).hours.get(WEEKDAYS[day.weekday()], ()))


def why_not(practice: Practice, doctor_id: str, service_id: str, start: datetime, busy: Iterable[Busy],
            now: datetime) -> str | None:
    """None if the time may be booked; else the plain reason it may not, for the agent to tell the patient."""
    doctor, service = practice.doctor(doctor_id), practice.service(service_id)
    if doctor is None:
        return f"There is no doctor {doctor_id!r} at {practice.name}."
    if service is None:
        return f"There is no service {service_id!r} at {practice.name}."
    if doctor.id not in service.doctors:
        names = ", ".join(practice.doctor(d).name for d in service.doctors)
        return f"{doctor.name} does not do {service.name}; it is done by {names}."
    local = start.astimezone(practice.zone)
    day, weekday = local.date(), DAY_NAMES[WEEKDAYS[local.weekday()]]
    if start < now:
        return "That time has passed."
    last = last_bookable_day(practice, now)
    if day > last:
        return (f"Bookings can be made up to {practice.booking.days_ahead} days ahead, until {DAY_NAMES[WEEKDAYS[last.weekday()]]} "
                f"{last.day} {last:%B}.")
    if not practice.working_hours(doctor.id, day):
        return f"{doctor.name} does not work on {weekday}s."
    end = local + timedelta(minutes=service.minutes)
    if not any(s <= local and end <= e for s, e in practice.working_hours(doctor.id, day)):
        return f"{doctor.name} works {_hours_text(practice, doctor.id, day)} on {weekday}s; {local:%H:%M} is outside that."
    if (local, end) not in _starts(practice, doctor.id, service.minutes, day):
        return (f"{local:%H:%M} is not one of the start times for {service.name} (every {service.minutes} minutes from the "
                "start of the doctor's hours); use free_times.")
    if start < now + timedelta(minutes=practice.booking.notice_minutes):
        return f"Bookings need {practice.booking.notice_minutes} minutes' notice."
    if _clashes(local, end, doctor.id, busy):
        return f"{local:%H:%M} is already booked."
    return None
