"""The calendar and messenger connectors' stand-ins (spec 023 FR-022; contracts/connectors.md)."""

import asyncio
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from order_agent.jobs.capabilities.connectors import (MAX_REASON, Answer, Appointment, DeskConnectors, MemoryCalendar,
                                                      MemoryMessenger, NoMessenger)
from order_agent.model.slots import Busy

KARACHI = ZoneInfo("Asia/Karachi")
TEN = datetime(2027, 1, 5, 10, tzinfo=KARACHI)


def booking(start=TEN, phone="+923001234567", provider="ayesha-khan", status="booked", id=""):
    return Appointment(id=id, business_id="demo_clinic", provider_id=provider, service_id="consultation", start=start,
                       end=start + timedelta(minutes=20), patient_name="Ali Raza", phone=phone, status=status)


def test_answers_are_done_failed_or_unknown_with_a_short_reason():
    assert Answer.done().status == "done"
    assert Answer.failed("x" * 500).reason == "x" * MAX_REASON
    assert Answer.unknown("no answer").status == "unknown"


async def test_the_memory_calendar_keeps_bookings_and_blocks():
    block = Busy(TEN + timedelta(hours=2), TEN + timedelta(hours=3), "")
    calendar = MemoryCalendar(blocks=[block])
    answer, event_id = await calendar.create(booking())
    assert answer == Answer.done() and event_id
    busy = await calendar.busy(TEN - timedelta(hours=1), TEN + timedelta(hours=4))
    assert busy == [Busy(TEN, TEN + timedelta(minutes=20), "ayesha-khan"), block]
    assert await calendar.busy(TEN + timedelta(hours=5), TEN + timedelta(hours=6)) == []
    found = await calendar.find("+923001234567", TEN.replace(hour=0), TEN.replace(hour=23))
    assert [a.id for a in found] == [event_id] and found[0].patient_name == "Ali Raza"
    assert await calendar.find("+923009999999", TEN.replace(hour=0), TEN.replace(hour=23)) == []


async def test_a_cancelled_booking_is_neither_busy_nor_found():
    calendar = MemoryCalendar()
    _, event_id = await calendar.create(booking())
    cancelled = (await calendar.find("+923001234567", TEN.replace(hour=0), TEN.replace(hour=23)))[0]
    assert await calendar.update(cancelled.with_status("cancelled")) == Answer.done()
    assert await calendar.busy(TEN.replace(hour=0), TEN.replace(hour=23)) == []
    assert await calendar.find("+923001234567", TEN.replace(hour=0), TEN.replace(hour=23)) == []


async def test_an_update_moves_a_booking_and_an_unknown_id_fails():
    calendar = MemoryCalendar()
    _, event_id = await calendar.create(booking())
    moved = (await calendar.find("+923001234567", TEN.replace(hour=0), TEN.replace(hour=23)))[0].moved_to(TEN + timedelta(hours=1))
    assert await calendar.update(moved) == Answer.done()
    assert calendar.events[event_id].start == TEN + timedelta(hours=1)
    assert (await calendar.update(booking(id="nope"))).status == "failed"


async def test_a_calendar_can_be_made_to_fail_or_hang_for_tests():
    calendar = MemoryCalendar()
    calendar.fail_next("failed", "the calendar said no")
    assert await calendar.create(booking()) == (Answer.failed("the calendar said no"), "")
    calendar.fail_next("unknown", "no answer")
    assert await calendar.busy(TEN, TEN + timedelta(hours=1)) == Answer.unknown("no answer")
    calendar.hang_next()
    with pytest.raises(asyncio.TimeoutError):
        await asyncio.wait_for(calendar.create(booking()), 0.05)
    assert calendar.events == {}  # a call that hung saved nothing


async def test_the_messengers():
    messenger = MemoryMessenger()
    assert await messenger.send("+923001234567", "Booked.") == Answer.done()
    messenger.fail_next("failed", "not on the test list")
    assert (await messenger.send("+923001234567", "Again.")).reason == "not on the test list"
    assert messenger.sent == [("+923001234567", "Booked.")]
    answer = await NoMessenger().send("+923001234567", "Hi")
    assert answer.status == "failed" and "not set up" in answer.reason


def test_a_desk_is_built_with_its_connectors():
    desk = DeskConnectors(calendar=MemoryCalendar(), messenger=NoMessenger())
    assert desk.staff_number is None
