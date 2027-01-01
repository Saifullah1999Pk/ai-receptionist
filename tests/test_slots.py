"""Free times, worked out in code (spec 023 FR-007, FR-009, SC-002; data-model.md "Slot")."""

import random
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from order_agent.model.practice import load_business
from order_agent.model.slots import Busy, Slot, free_slots, last_bookable_day, why_not

PRACTICE = load_business(Path("verticals/clinic")).practice
KARACHI = ZoneInfo("Asia/Karachi")
MONDAY = date(2027, 1, 4)


def at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=KARACHI)


NOW = at(MONDAY, 8)  # Monday 08:00 in Karachi


def starts(slots: list[Slot]) -> list[str]:
    return [f"{s.start:%H:%M}" for s in slots]


def test_the_doctors_hours_in_slots_of_the_services_length():
    slots = free_slots(PRACTICE, "ayesha-khan", "consultation", MONDAY, [], NOW)
    assert starts(slots)[:4] == ["10:00", "10:20", "10:40", "11:00"] and starts(slots)[-1] == "13:40"
    assert len(slots) == 12 and all(s.end - s.start == timedelta(minutes=20) for s in slots)
    assert {(s.provider_id, s.service_id) for s in slots} == {("ayesha-khan", "consultation")}


def test_booked_times_are_not_free():
    busy = [Busy(at(MONDAY, 10), at(MONDAY, 10, 20), "ayesha-khan"), Busy(at(MONDAY, 10, 50), at(MONDAY, 11, 10), "ayesha-khan")]
    assert starts(free_slots(PRACTICE, "ayesha-khan", "consultation", MONDAY, busy, NOW))[:3] == ["10:20", "11:20", "11:40"]


def test_another_doctors_booking_does_not_matter_but_a_clinic_block_does():
    other = [Busy(at(MONDAY, 10), at(MONDAY, 14), "bilal-ahmed")]
    assert len(free_slots(PRACTICE, "ayesha-khan", "consultation", MONDAY, other, NOW)) == 12
    block = [Busy(at(MONDAY, 10), at(MONDAY, 12), "")]  # added by hand, for every doctor
    assert starts(free_slots(PRACTICE, "ayesha-khan", "consultation", MONDAY, block, NOW))[0] == "12:00"


def test_no_time_within_the_notice_or_in_the_past():
    now = at(MONDAY, 11, 5)  # an hour's notice: 12:05 at the earliest
    assert starts(free_slots(PRACTICE, "ayesha-khan", "consultation", MONDAY, [], now))[0] == "12:20"
    assert free_slots(PRACTICE, "ayesha-khan", "consultation", MONDAY - timedelta(days=7), [], now) == []


def test_a_server_clock_in_utc_gives_the_same_times():
    utc_now = NOW.astimezone(timezone.utc)  # 03:00 UTC
    assert free_slots(PRACTICE, "ayesha-khan", "consultation", MONDAY, [], utc_now) == \
        free_slots(PRACTICE, "ayesha-khan", "consultation", MONDAY, [], NOW)
    late = at(MONDAY, 23, 30).astimezone(timezone.utc)  # still Monday in Karachi, Monday 18:30 UTC
    assert last_bookable_day(PRACTICE, late) == MONDAY + timedelta(days=14)


def test_no_time_beyond_the_days_ahead():
    assert last_bookable_day(PRACTICE, NOW) == date(2027, 1, 18)
    assert free_slots(PRACTICE, "ayesha-khan", "consultation", date(2027, 1, 18), [], NOW) != []
    assert free_slots(PRACTICE, "ayesha-khan", "consultation", date(2027, 1, 19), [], NOW) == []


def test_a_day_off_and_a_service_the_doctor_does_not_do_have_no_times():
    assert free_slots(PRACTICE, "ayesha-khan", "consultation", MONDAY + timedelta(days=4), [], NOW) == []  # Friday
    assert free_slots(PRACTICE, "ayesha-khan", "vaccination", MONDAY, [], NOW) == []


@pytest.mark.parametrize("doctor, service, start, busy, reason", [
    ("ayesha-khan", "consultation", at(MONDAY, 11), [], None),
    ("ayesha-khan", "consultation", at(MONDAY + timedelta(days=4), 11), [], "Dr Ayesha Khan does not work on Fridays"),
    ("ayesha-khan", "consultation", at(MONDAY, 15), [], "Dr Ayesha Khan works 10:00-14:00 on Mondays"),
    ("ayesha-khan", "consultation", at(MONDAY, 13, 50), [], "Dr Ayesha Khan works 10:00-14:00 on Mondays"),
    ("ayesha-khan", "consultation", at(MONDAY, 11, 10), [], "not one of the start times"),
    ("ayesha-khan", "consultation", at(MONDAY, 11), [Busy(at(MONDAY, 11), at(MONDAY, 11, 20), "ayesha-khan")],
     "11:00 is already booked"),
    ("ayesha-khan", "consultation", at(MONDAY, 11), [Busy(at(MONDAY, 10, 50), at(MONDAY, 11, 5), "")],
     "11:00 is already booked"),
    ("ayesha-khan", "consultation", at(MONDAY, 8, 30), [], "works 10:00-14:00"),
    ("ayesha-khan", "consultation", at(MONDAY - timedelta(days=7), 11), [], "has passed"),
    ("ayesha-khan", "consultation", at(MONDAY, 10, 40), [], None),
    ("ayesha-khan", "consultation", at(date(2027, 1, 25), 11), [], "up to 14 days ahead"),
    ("ayesha-khan", "vaccination", at(MONDAY, 11), [], "Dr Ayesha Khan does not do Child vaccination"),
    ("nobody", "consultation", at(MONDAY, 11), [], "no doctor"),
    ("ayesha-khan", "massage", at(MONDAY, 11), [], "no service"),
])
def test_why_a_time_cannot_be_booked(doctor, service, start, busy, reason):
    found = why_not(PRACTICE, doctor, service, start, busy, NOW)
    assert found is None if reason is None else reason in found


def test_the_notice_is_a_reason_too():
    assert "60 minutes' notice" in why_not(PRACTICE, "ayesha-khan", "consultation", at(MONDAY, 11), [], at(MONDAY, 10, 30))


def test_a_vaccination_with_dr_bilal_on_saturday_morning():
    saturday = MONDAY + timedelta(days=5)
    slots = free_slots(PRACTICE, "bilal-ahmed", "vaccination", saturday, [], NOW)
    assert starts(slots)[:2] == ["10:00", "10:15"] and starts(slots)[-1] == "12:45"


# --- SC-002: over many random calendars, no slot ever breaks a rule


def _random_busy(rng: random.Random, day: date) -> list[Busy]:
    found = []
    for _ in range(rng.randint(0, 12)):
        start = at(day, rng.randint(8, 21), rng.choice((0, 5, 10, 15, 20, 30, 40, 45, 50)))
        found.append(Busy(start, start + timedelta(minutes=rng.choice((10, 15, 20, 30, 45, 60, 90))),
                          rng.choice(("", "ayesha-khan", "bilal-ahmed", "sara-malik"))))
    return found


def _breaks_a_rule(slot: Slot, busy: list[Busy], now: datetime) -> str | None:
    hours = PRACTICE.working_hours(slot.provider_id, slot.start.date())
    if not any(start <= slot.start and slot.end <= end for start, end in hours):
        return "outside the doctor's hours"
    if slot.start < now + timedelta(minutes=PRACTICE.booking.notice_minutes):
        return "in the past or within the notice"
    if slot.start.astimezone(KARACHI).date() > now.astimezone(KARACHI).date() + timedelta(days=PRACTICE.booking.days_ahead):
        return "beyond the days ahead"
    if any(b.provider_id in ("", slot.provider_id) and b.start < slot.end and slot.start < b.end for b in busy):
        return "over a busy time"
    if slot.provider_id not in PRACTICE.service(slot.service_id).providers:
        return "a service the doctor does not do"
    return None


def test_no_free_time_ever_breaks_a_rule_over_500_random_calendars():
    rng = random.Random(2027)
    pairs = [(d, s.id) for s in PRACTICE.services for d in s.providers]
    checked = 0
    for _ in range(500):
        now = at(MONDAY, 0) + timedelta(minutes=rng.randint(0, 20 * 24 * 60))
        day = now.astimezone(KARACHI).date() + timedelta(days=rng.randint(-2, 18))
        busy = _random_busy(rng, day)
        doctor, service = rng.choice(pairs)
        for slot in free_slots(PRACTICE, doctor, service, day, busy, now):
            assert _breaks_a_rule(slot, busy, now) is None, (slot, _breaks_a_rule(slot, busy, now))
            assert why_not(PRACTICE, doctor, service, slot.start, busy, now) is None
            checked += 1
        # a random start time: why_not lets it through only if it breaks no rule
        start = at(day, rng.randint(8, 21), rng.choice((0, 10, 15, 20, 30, 40, 45)))
        minutes = PRACTICE.service(service).minutes
        if why_not(PRACTICE, doctor, service, start, busy, now) is None:
            assert _breaks_a_rule(Slot(doctor, service, start, start + timedelta(minutes=minutes)), busy, now) is None
    assert checked > 1000  # the calendars were not all empty of free times
