"""The appointments capability (spec 023 User Stories 2 and 4): free times, a booking read back and agreed before it
is saved, the calendar's answer told truthfully, the patient's WhatsApp message, and changes to a found booking. With
in-memory connectors and a fixed clock (FR-022)."""

import asyncio
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from order_agent.jobs.capabilities.appointments import ENFORCES, AppointmentsCapability
from order_agent.jobs.capabilities.connectors import (Appointment, DeskConnectors, MemoryCalendar, MemoryMessenger,
                                                      NoMessenger)
from order_agent.jobs.capabilities.registry import DESK_CAPABILITIES, DeskContext
from order_agent.model.practice import load_business
from order_agent.model.slots import Busy

CLINIC = load_business(Path("verticals/clinic"))
KARACHI = ZoneInfo("Asia/Karachi")
NOW = datetime(2027, 1, 4, 8, 0, tzinfo=KARACHI)  # Monday 08:00
TUESDAY = datetime(2027, 1, 5, tzinfo=KARACHI)
PHONE = "+923001234567"
STAFF = "+923330000000"


def at(hour, minute=0, day=TUESDAY):
    return day.replace(hour=hour, minute=minute)


def booked(start, provider="ayesha-khan", phone=PHONE, id="", status="booked", service="consultation", minutes=20):
    return Appointment(id=id, business_id="demo_clinic", provider_id=provider, service_id=service, start=start,
                       end=start + timedelta(minutes=minutes), patient_name="Ali Raza", phone=phone, status=status)


class Desk:
    """One call's appointments capability, with its calendar and messenger to look at."""

    def __init__(self, appointments=(), blocks=(), messenger=None, staff=STAFF, now=NOW):
        self.calendar = MemoryCalendar(appointments, blocks)
        self.messenger = messenger or MemoryMessenger()
        connectors = DeskConnectors(self.calendar, self.messenger, staff)
        self.cap: AppointmentsCapability = DESK_CAPABILITIES["appointments"](DeskContext(CLINIC, connectors, lambda: now))

    def run(self, tool, **arguments):
        return asyncio.run(self.cap.dispatch(tool, arguments))

    def agree(self, yes="Yes, please."):
        read = self.run("read_back")
        assert read.ok, read.message
        self.cap.said(self.cap.read_back_text)
        self.cap.heard(yes)
        return self.run("save")

    def book(self, start="2027-01-05T11:00", name="Ali Raza", phone="0300 1234567", provider="Dr Khan",
             service="consultation"):
        prepared = self.run("prepare_booking", service=service, provider=provider, start=start, name=name, phone=phone)
        assert prepared.ok, prepared.message
        return self.agree()


def test_it_checks_its_policies():
    assert ENFORCES == {"free-times-only", "read-back-first", "clear-yes", "book-once", "calendar-truth",
                        "message-truth"}
    assert Desk().cap.slow_tools >= {"free_times", "save", "find_booking"}


# --- free times (Story 2 scenario 1)


def test_free_times_skip_what_is_booked():
    desk = Desk(appointments=[booked(at(10))])
    answer = desk.run("free_times", service="consultation", provider="Dr Khan", date="2027-01-05")
    assert answer.ok and "Tuesday 5 January" in answer.message and "Dr Ayesha Khan" in answer.message
    assert "10:20" in answer.message and "2027-01-05T10:20" in answer.message
    assert "10:00" not in answer.message.replace("10:00-14:00", "")


def test_free_times_by_weekday_and_tomorrow():
    desk = Desk()
    assert "Tuesday 5 January" in desk.run("free_times", service="consultation", date="tomorrow").message
    assert "Thursday 7 January" in desk.run("free_times", service="consultation", date="Thursday").message


def test_free_times_on_a_day_off_give_the_next_day_with_times():
    answer = Desk().run("free_times", service="consultation", date="2027-01-08")  # Friday
    assert answer.ok and "none on Friday 8 January" in answer.message and "Monday 11 January" in answer.message


def test_free_times_for_any_provider_of_the_service():
    answer = Desk().run("free_times", service="follow up", date="2027-01-05")
    assert "Dr Ayesha Khan" in answer.message and "Dr Sara Malik" in answer.message


@pytest.mark.parametrize("arguments, words", [
    ({"service": "massage", "date": "2027-01-05"}, "no service"),
    ({"service": "vaccination", "provider": "Dr Khan", "date": "2027-01-05"}, "does not do Child vaccination"),
    ({"service": "consultation", "date": "someday"}, "a date like 2027-01-05"),
    ({"service": "consultation", "date": "2027-02-20"}, "up to 14 days ahead"),
])
def test_free_times_refusals_say_why(arguments, words):
    answer = Desk().run("free_times", **arguments)
    assert not answer.ok and words in answer.message


def test_free_times_when_the_calendar_does_not_answer():
    desk = Desk()
    desk.calendar.fail_next("unknown", "no answer")
    answer = desk.run("free_times", service="consultation", date="2027-01-05")
    assert not answer.ok and "cannot see the free times" in answer.message


# --- booking (Story 2 scenarios 2 and 3)


def test_a_booking_is_saved_after_the_read_back_and_a_clear_yes():
    desk = Desk()
    saved = desk.book()
    assert saved.ok, saved.message
    [event] = desk.calendar.events.values()
    assert (event.provider_id, event.service_id, event.start, event.patient_name, event.phone) == \
        ("ayesha-khan", "consultation", at(11), "Ali Raza", PHONE)
    assert "Booked" in saved.message and "WhatsApp message was sent" in saved.message
    [(to, text)] = desk.messenger.sent
    assert to == PHONE
    for words in ("Shifa Family Clinic", "Dr Ayesha Khan", "General consultation", "Tuesday 5 January", "11:00",
                  "House 12, Street 5, F-8/3, Islamabad"):
        assert words in text


def test_the_read_back_says_everything_and_the_number_digit_by_digit():
    desk = Desk()
    desk.run("prepare_booking", service="consultation", provider="ayesha-khan", start="2027-01-05T11:00",
             name="Ali Raza", phone="+92 300 1234567")
    text = desk.run("read_back").message
    for words in ("General consultation", "Dr Ayesha Khan", "Tuesday 5 January", "11:00", "Ali Raza",
                  "0 3 0 0, 1 2 3, 4 5 6 7", "Shall I book it?"):
        assert words in text


def test_nothing_is_saved_without_the_read_back():
    desk = Desk()
    desk.run("prepare_booking", service="consultation", provider="Dr Khan", start="2027-01-05T11:00", name="Ali",
             phone="03001234567")
    desk.cap.heard("Yes.")
    assert not desk.run("save").ok and desk.calendar.events == {}


def test_nothing_is_saved_before_the_read_back_was_heard_in_full():
    desk = Desk()
    desk.run("prepare_booking", service="consultation", provider="Dr Khan", start="2027-01-05T11:00", name="Ali",
             phone="03001234567")
    desk.run("read_back")
    desk.cap.said("Let me read that back: a consultation with Dr Ayesha Khan.")  # no day, time or number
    desk.cap.heard("Yes.")
    answer = desk.run("save")
    assert not answer.ok and "read_back" in answer.message and desk.calendar.events == {}


@pytest.mark.parametrize("line", ["Hmm, maybe.", "Yes, but make it 11:20.", "Wait.", "Is that the morning?", "No."])
def test_nothing_is_saved_without_a_clear_yes(line):
    desk = Desk()
    desk.run("prepare_booking", service="consultation", provider="Dr Khan", start="2027-01-05T11:00", name="Ali",
             phone="03001234567")
    desk.run("read_back")
    desk.cap.said(desk.cap.read_back_text)
    desk.cap.heard(line)
    assert not desk.run("save").ok and desk.calendar.events == {}


def test_a_yes_taken_back_does_not_count():
    desk = Desk()
    desk.run("prepare_booking", service="consultation", provider="Dr Khan", start="2027-01-05T11:00", name="Ali",
             phone="03001234567")
    desk.run("read_back")
    desk.cap.said(desk.cap.read_back_text)
    desk.cap.heard("Yes.")
    desk.cap.heard("Actually, wait.")
    assert not desk.run("save").ok


def test_yes_book_it_is_a_clear_yes():
    desk = Desk()
    desk.run("prepare_booking", service="consultation", provider="Dr Khan", start="2027-01-05T11:00", name="Ali",
             phone="03001234567")
    assert desk.agree("Yes, book it please.").ok


# --- a change after the read-back (Story 2 scenario 4)


def test_a_change_after_the_read_back_needs_a_new_read_back():
    desk = Desk()
    desk.run("prepare_booking", service="consultation", provider="Dr Khan", start="2027-01-05T11:00", name="Ali",
             phone="03001234567")
    desk.run("read_back")
    desk.cap.said(desk.cap.read_back_text)
    desk.run("prepare_booking", service="consultation", provider="Dr Khan", start="2027-01-05T11:20", name="Ali",
             phone="03001234567")
    desk.cap.heard("Yes.")
    assert not desk.run("save").ok and desk.calendar.events == {}
    assert desk.agree().ok and next(iter(desk.calendar.events.values())).start == at(11, 20)


# --- the checks before saving (FR-007, FR-008, FR-009; Story 2 scenario 5)


@pytest.mark.parametrize("arguments, words", [
    ({"start": "2027-01-05T10:00"}, "10:00 is already booked"),
    ({"start": "2027-01-08T11:00"}, "does not work on Fridays"),
    ({"start": "2027-01-05T11:10"}, "not one of the start times"),
    ({"start": "tuesday at 11"}, "YYYY-MM-DDTHH:MM"),
    ({"phone": "0423 1234567"}, "digit by digit"),
    ({"name": ""}, "name"),
    ({"service": "vaccination"}, "does not do Child vaccination"),
])
def test_a_booking_that_breaks_a_rule_is_refused_with_why(arguments, words):
    desk = Desk(appointments=[booked(at(10))])
    values = {"service": "consultation", "provider": "Dr Khan", "start": "2027-01-05T11:00", "name": "Ali",
              "phone": "03001234567", **arguments}
    answer = desk.run("prepare_booking", **values)
    assert not answer.ok and words in answer.message


def test_a_time_taken_between_the_offer_and_the_yes_is_not_saved():
    desk = Desk()
    desk.run("prepare_booking", service="consultation", provider="Dr Khan", start="2027-01-05T11:00", name="Ali",
             phone="03001234567")
    desk.run("read_back")
    desk.cap.said(desk.cap.read_back_text)
    desk.cap.heard("Yes.")
    asyncio.run(desk.calendar.create(booked(at(11), phone="+923219999999")))  # someone else, meanwhile
    answer = desk.run("save")
    assert not answer.ok and "has just gone" in answer.message and "free_times" in answer.message
    assert len(desk.calendar.events) == 1


def test_a_block_added_by_the_clinic_is_respected():
    desk = Desk(blocks=[Busy(at(10), at(14), "")])
    answer = desk.run("prepare_booking", service="consultation", provider="Dr Khan", start="2027-01-05T11:00",
                      name="Ali", phone="03001234567")
    assert not answer.ok and "already booked" in answer.message


# --- one new booking per call (FR-011)


def test_one_new_booking_per_call_and_a_repeated_save_saves_nothing_more():
    desk = Desk()
    assert desk.book().ok
    again = desk.run("save")
    assert not again.ok and len(desk.calendar.events) == 1
    second = desk.run("prepare_booking", service="consultation", provider="Dr Khan", start="2027-01-05T12:00",
                      name="Sana", phone="03211234567")
    assert not second.ok and "one new appointment per call" in second.message


# --- the calendar's answer, told truthfully (FR-010; Story 2 scenario 6)


def prepared_and_agreed(desk):
    desk.run("prepare_booking", service="consultation", provider="Dr Khan", start="2027-01-05T11:00", name="Ali",
             phone="03001234567")
    desk.run("read_back")
    desk.cap.said(desk.cap.read_back_text)
    desk.cap.heard("Yes.")


def after_the_recheck(desk, script):
    """``script(calendar)`` runs once the save's re-check of the calendar has answered: it scripts the save itself."""
    real_busy = desk.calendar.busy

    async def busy(start, end):
        answer = await real_busy(start, end)
        script(desk.calendar)
        return answer

    desk.calendar.busy = busy


def test_a_calendar_that_says_no_books_nothing_and_says_why():
    desk = Desk()
    prepared_and_agreed(desk)
    after_the_recheck(desk, lambda calendar: calendar.fail_next("failed", "quota exceeded"))
    answer = desk.run("save")
    assert not answer.ok and "not booked" in answer.message and "quota exceeded" in answer.message
    assert desk.calendar.events == {} and desk.messenger.sent == [] and desk.cap.outcome() is None


def test_a_save_the_calendar_does_not_answer_is_never_said_as_booked_and_the_staff_are_told():
    desk = Desk()
    desk.cap.answer_seconds = 0.05
    prepared_and_agreed(desk)
    after_the_recheck(desk, lambda calendar: calendar.hang_next())
    answer = desk.run("save")
    assert not answer.ok and "could not confirm" in answer.message and "will contact" in answer.message
    assert desk.cap.outcome() == "unconfirmed"
    [(to, text)] = desk.messenger.sent
    assert to == STAFF and "Ali" in text and "not confirmed" in text
    desk.cap.heard("Yes.")
    assert not desk.run("save").ok  # never retried


# --- the message (FR-014, FR-015)


def test_a_message_that_cannot_be_sent_leaves_the_booking_and_says_so():
    desk = Desk(messenger=NoMessenger())
    answer = desk.book()
    assert answer.ok and len(desk.calendar.events) == 1
    assert "could not be sent" in answer.message and "not set up" in answer.message
    part = desk.cap.report_part()
    assert part["messages"][0]["answer"]["status"] == "failed" and part["messages"][0]["to"] == "****4567"


# --- what may be said (SC-005)


@pytest.mark.parametrize("sentence", [
    "You're booked for Tuesday at 11.", "It's booked.", "Your appointment is confirmed.",
    "I've booked you in with Dr Khan.", "All done, you are booked.", "I've sent you a WhatsApp message.",
    "Your appointment has been cancelled.", "I have moved your appointment to Wednesday.",
])
def test_no_claim_before_the_calendar_or_whatsapp_said_so(sentence):
    assert Desk().cap.check_sentence(sentence) is not None


@pytest.mark.parametrize("sentence", [
    "Shall I book it?", "Once you say yes, I'll book it.", "Dr Khan is fully booked on Friday.",
    "11:00 is already booked; 11:20 is free.", "It is not booked yet.", "I couldn't book it, I'm sorry.",
    "I'll send you a WhatsApp message once it's booked.",
])
def test_questions_and_plain_facts_are_not_claims(sentence):
    assert Desk().cap.check_sentence(sentence) is None


def test_after_the_calendar_and_whatsapp_said_so_the_claims_may_be_said():
    desk = Desk()
    desk.book()
    assert desk.cap.check_sentence("You're booked for Tuesday at 11.") is None
    assert desk.cap.check_sentence("I've sent you a WhatsApp message.") is None
    assert desk.cap.check_sentence("Your appointment has been cancelled.") is not None


def test_the_report_part_and_the_result_lines():
    desk = Desk()
    desk.book()
    part = desk.cap.report_part()
    [change] = part["changes"]
    assert change["kind"] == "new" and change["answer"]["status"] == "done" and change["phone"] == "****4567"
    assert desk.cap.outcome() == "booked"
    assert desk.cap.result_lines() == ["Booked: General consultation with Dr Ayesha Khan, Tuesday 5 January at 11:00",
                                       "WhatsApp message: sent"]


def test_the_call_may_not_end_while_a_save_is_waiting():
    desk = Desk()
    desk.cap.state = "saving"
    assert "being saved" in desk.cap.busy_reason()


# --- User Story 4: a booking made before


def with_booking(**extra):
    return Desk(appointments=[booked(at(11), id="evt-1")], **extra)


def test_a_booking_is_found_by_number_and_date_and_only_its_own_details_are_read_out():
    desk = with_booking()
    answer = desk.run("find_booking", phone="0300 1234567", date="2027-01-05")
    assert answer.ok and "evt-1" in answer.message
    assert "General consultation with Dr Ayesha Khan, Tuesday 5 January at 11:00" in answer.message
    assert "Ali Raza" not in answer.message  # FR-012: the time, provider and service only


@pytest.mark.parametrize("arguments", [{"phone": "0300 1234567", "date": "2027-01-06"},
                                       {"phone": "0321 7654321", "date": "2027-01-05"}])
def test_no_booking_for_that_number_and_date_is_said_plainly(arguments):
    answer = with_booking().run("find_booking", **arguments)
    assert answer.ok and "no appointment" in answer.message.lower() and "evt-1" not in answer.message


def test_a_booking_found_is_moved_as_one_change_after_a_yes():
    desk = with_booking()
    desk.run("find_booking", phone="03001234567", date="2027-01-05")
    prepared = desk.run("prepare_move", booking="evt-1", start="2027-01-06T12:00")
    assert prepared.ok, prepared.message
    read = desk.run("read_back")
    assert "moves to Wednesday 6 January at 12:00" in read.message and "Shall I move it?" in read.message
    desk.cap.said(desk.cap.read_back_text)
    desk.cap.heard("Yes, move it.")
    saved = desk.run("save")
    assert saved.ok and "Moved" in saved.message
    [event] = desk.calendar.events.values()  # moved, not copied
    assert event.id == "evt-1" and event.start == at(12, day=TUESDAY + timedelta(days=1))
    [(to, text)] = desk.messenger.sent
    assert to == PHONE and "Your appointment has moved" in text and "Wednesday 6 January at 12:00" in text
    assert desk.cap.outcome() == "changed"


def test_a_move_to_a_later_time_the_same_day_over_its_own_slot_is_allowed():
    desk = Desk(appointments=[booked(at(11), id="evt-1", minutes=20)])
    desk.run("find_booking", phone="03001234567", date="2027-01-05")
    assert desk.run("prepare_move", booking="evt-1", start="2027-01-05T11:20").ok


def test_a_move_to_a_time_that_is_not_free_is_refused():
    desk = Desk(appointments=[booked(at(11), id="evt-1"), booked(at(12), phone="+923219999999", id="evt-2")])
    desk.run("find_booking", phone="03001234567", date="2027-01-05")
    answer = desk.run("prepare_move", booking="evt-1", start="2027-01-05T12:00")
    assert not answer.ok and "12:00 is already booked" in answer.message


def test_a_move_that_the_calendar_does_not_save_keeps_the_old_time():
    desk = with_booking()
    desk.run("find_booking", phone="03001234567", date="2027-01-05")
    desk.run("prepare_move", booking="evt-1", start="2027-01-06T12:00")
    desk.run("read_back")
    desk.cap.said(desk.cap.read_back_text)
    desk.cap.heard("Yes.")
    after_the_recheck(desk, lambda calendar: calendar.fail_next("failed", "the calendar said no"))
    assert not desk.run("save").ok
    assert desk.calendar.events["evt-1"].start == at(11) and desk.messenger.sent == []


def test_a_booking_found_is_cancelled_after_a_yes():
    desk = with_booking()
    desk.run("find_booking", phone="03001234567", date="2027-01-05")
    assert desk.run("prepare_cancel", booking="evt-1").ok
    read = desk.run("read_back")
    assert "cancel your General consultation with Dr Ayesha Khan, Tuesday 5 January at 11:00" in read.message
    desk.cap.said(desk.cap.read_back_text)
    desk.cap.heard("Yes, cancel it.")
    saved = desk.run("save")
    assert saved.ok and desk.calendar.events["evt-1"].status == "cancelled"
    assert "Your appointment is cancelled" in desk.messenger.sent[0][1]
    assert desk.cap.check_sentence("Your appointment has been cancelled.") is None


def test_a_confirmation_needs_no_yes_and_marks_it_confirmed():
    desk = with_booking()
    desk.run("find_booking", phone="03001234567", date="2027-01-05")
    answer = desk.run("confirm_booking", booking="evt-1")
    assert answer.ok and "confirmed" in answer.message
    assert desk.calendar.events["evt-1"].status == "confirmed" and desk.messenger.sent == []
    assert desk.cap.check_sentence("Your appointment is confirmed.") is None
    assert desk.cap.outcome() == "changed"
    assert desk.cap.result_lines() == ["Confirmed: General consultation with Dr Ayesha Khan, Tuesday 5 January at 11:00"]


def test_a_confirmation_the_calendar_does_not_answer_is_not_said_as_confirmed():
    desk = with_booking()
    desk.cap.answer_seconds = 0.05
    desk.run("find_booking", phone="03001234567", date="2027-01-05")
    desk.calendar.hang_next()
    answer = desk.run("confirm_booking", booking="evt-1")
    assert not answer.ok and "could not confirm" in answer.message
    assert desk.cap.check_sentence("Your appointment is confirmed.") is not None


@pytest.mark.parametrize("tool, arguments", [
    ("prepare_move", {"booking": "evt-1", "start": "2027-01-06T12:00"}),
    ("prepare_cancel", {"booking": "evt-1"}),
    ("confirm_booking", {"booking": "evt-1"}),
    ("prepare_cancel", {"booking": "evt-9"}),
])
def test_only_a_booking_find_booking_gave_in_this_call_can_be_changed(tool, arguments):
    desk = with_booking()
    if arguments["booking"] == "evt-9":
        desk.run("find_booking", phone="03001234567", date="2027-01-05")
    answer = desk.run(tool, **arguments)
    assert not answer.ok and "find_booking" in answer.message


def test_a_cancelled_booking_is_not_found_again():
    desk = Desk(appointments=[booked(at(11), id="evt-1", status="cancelled")])
    assert "no appointment" in desk.run("find_booking", phone="03001234567", date="2027-01-05").message.lower()


def test_a_move_and_a_new_booking_in_one_call():
    desk = with_booking()
    desk.run("find_booking", phone="03001234567", date="2027-01-05")
    desk.run("prepare_move", booking="evt-1", start="2027-01-06T12:00")
    assert desk.agree().ok
    assert desk.book(start="2027-01-07T11:00").ok  # a move is not a new booking (FR-011)
    assert len(desk.calendar.events) == 2


# --- the review of 2027-01-02


@pytest.mark.parametrize("sentence", [
    "You're booked for Monday at 10:00, anything else?",
    "Your appointment is booked, and you will get a WhatsApp message shortly.",
    "Perfect, you're booked for Monday, you can expect a WhatsApp soon.",
    "Booked for Monday at 10:00 with Dr Khan.",
    "Your appointment is now confirmed for when you arrive Monday.",
    "Your booking is all set for Monday.",
    "You'll get a WhatsApp message with the details.",
])
def test_claims_the_review_found_are_not_said_before_they_are_true(sentence):
    assert Desk().cap.check_sentence(sentence) is not None


@pytest.mark.parametrize("sentence", [
    "Sorry, it's already booked, but 11:00 is free.",
    "Once it's booked, you'll get a WhatsApp message.",
    "If you say yes, you'll be booked for Monday.",
])
def test_plain_facts_and_promises_after_a_condition_are_said(sentence):
    assert Desk().cap.check_sentence(sentence) is None


def test_after_a_booking_whose_message_failed_no_message_is_promised():
    desk = Desk(messenger=NoMessenger())
    desk.book()
    assert desk.cap.check_sentence("You're booked.") is None
    assert desk.cap.check_sentence("You'll get a WhatsApp message shortly.") is not None


@pytest.mark.parametrize("line", ["Cancel it.", "Change it.", "Change that.", "Move it."])
def test_a_yes_to_a_new_booking_is_taken_back_by_another_verb(line):
    desk = Desk()
    desk.run("prepare_booking", service="consultation", provider="Dr Khan", start="2027-01-05T11:00", name="Ali",
             phone="03001234567")
    desk.run("read_back")
    desk.cap.said(desk.cap.read_back_text)
    desk.cap.heard("Yes.")
    desk.cap.heard(line)
    assert not desk.run("save").ok


@pytest.mark.parametrize("line", ["Yes, change it.", "Yes, cancel it.", "Okay, change that."])
def test_another_verb_is_not_a_yes_to_a_new_booking(line):
    desk = Desk()
    desk.run("prepare_booking", service="consultation", provider="Dr Khan", start="2027-01-05T11:00", name="Ali",
             phone="03001234567")
    desk.run("read_back")
    desk.cap.said(desk.cap.read_back_text)
    desk.cap.heard(line)
    assert not desk.run("save").ok


def test_a_yes_to_a_cancellation_said_twice_still_counts():
    desk = with_booking()
    desk.run("find_booking", phone="03001234567", date="2027-01-05")
    desk.run("prepare_cancel", booking="evt-1")
    desk.run("read_back")
    desk.cap.said(desk.cap.read_back_text)
    desk.cap.heard("Yes.")
    desk.cap.heard("Yes, cancel it.")
    assert desk.run("save").ok


@pytest.mark.parametrize("tool, arguments", [("confirm_booking", {"booking": "evt-1"}),
                                             ("prepare_move", {"booking": "evt-1", "start": "2027-01-06T12:00"})])
def test_a_booking_cancelled_in_this_call_cannot_be_confirmed_or_moved(tool, arguments):
    desk = with_booking()
    desk.run("find_booking", phone="03001234567", date="2027-01-05")
    desk.run("prepare_cancel", booking="evt-1")
    assert desk.agree().ok
    answer = desk.run(tool, **arguments)
    assert not answer.ok and "cancelled" in answer.message
    assert desk.calendar.events["evt-1"].status == "cancelled"


def test_a_recheck_the_calendar_does_not_answer_saves_nothing_and_may_be_tried_again():
    """The review of 2027-01-02: nothing was written, so it is not 'unknown'; the caller may try again."""
    desk = Desk()
    desk.cap.answer_seconds = 0.05
    prepared_and_agreed(desk)
    desk.calendar.hang_next()
    answer = desk.run("save")
    assert not answer.ok and "not booked" in answer.message and desk.cap.outcome() is None
    assert desk.messenger.sent == []
    assert desk.agree().ok and len(desk.calendar.events) == 1


def test_next_monday_said_on_a_monday_is_a_week_later():
    desk = Desk()  # Monday 4 January
    assert "Monday 11 January" in desk.run("free_times", service="consultation", date="next Monday").message
    assert "Monday 4 January" in desk.run("free_times", service="consultation", date="Monday").message


# --- the re-review of 2027-01-02


@pytest.mark.parametrize("sentence", [
    "Your appointment for Monday at 10:00 is booked.", "Your appointment at 10.30 is booked.",
    "Your 10:00 appointment with Dr. Khan is confirmed.", "Your appointment with Dr. Khan at 10:00 on Tuesday is booked.",
])
def test_a_time_or_a_title_inside_a_claim_does_not_hide_it(sentence):
    assert Desk().cap.check_sentence(sentence) is not None


@pytest.mark.parametrize("sentence", [
    "You're booked for 10:00?",
    "I'm sorry, that day is fully booked, but Wednesday has times.", "I'm afraid Tuesday is all booked.",
    "Those times are all booked, but 11:20 is free.", "It's fully booked on Monday.",
    "Sorry, that time has just been booked by someone else.", "I've confirmed that 11:00 is free.",
    "We have changed nothing yet.", "You will get a WhatsApp message after I book it.",
    "I've sent your message to the staff, and someone will call you back.",
    "The staff will get your message and call you back.",
])
def test_true_sentences_the_re_review_found_are_said(sentence):
    assert Desk().cap.check_sentence(sentence) is None


# --- the second re-review of 2027-01-02


@pytest.mark.parametrize("sentence", [
    "You're all booked for Tuesday.", "You're all booked!", "Great, you're all booked with Dr Khan.",
    "I've just booked you in for Tuesday at 11:00.", "You're booked for Tuesday with no extra charge.",
    "You're booked — no need to worry.", "Your appointment at 10 a.m. is booked.",
    "Your appointment at 10 a.m. on Tuesday is confirmed.", "I've messaged you the details.",
    "You'll get a message with the details shortly.",
    "Great, you're all booked with Dr Khan and I'll send the details on WhatsApp.",
])
def test_claims_the_second_re_review_found_are_not_said_before_they_are_true(sentence):
    assert Desk().cap.check_sentence(sentence) is not None


@pytest.mark.parametrize("sentence", [
    "Tuesday is all booked, I'm afraid.", "Dr Khan is fully booked on Friday.", "It's fully booked on Monday.",
    "We have changed nothing yet.", "I've sent your question to the staff.",
    "The staff will get your message and call you back.",
])
def test_taken_times_and_staff_messages_are_still_said(sentence):
    assert Desk().cap.check_sentence(sentence) is None


# --- the third re-review of 2027-01-02


@pytest.mark.parametrize("sentence", [
    "We're fully booked on Tuesday, but Wednesday has times.", "I'm afraid we're fully booked that day.",
    "Sorry, we're all booked up on Monday.", "Sorry, the time you wanted is already booked.",
    "I'm afraid the 11:00 you asked for has just been booked by someone else.", "I see Tuesday is fully booked.",
    "I've sent the question on for you.", "I've messaged the staff for you.",
    "Let me know if your plans have changed.", "You've confirmed your number is 0 3 0 0, 1 2 3, 4 5 6 7.",
])
def test_true_sentences_the_third_re_review_found_are_said(sentence):
    assert Desk().cap.check_sentence(sentence) is None


@pytest.mark.parametrize("sentence", [
    "The 11:00 slot is now booked for you.", "A general consultation with Dr Khan is booked for Tuesday at 11:00.",
    "General consultation with Dr Ayesha Khan on Tuesday at 11:00 is booked for Ali Raza.",
    "Ali Raza is booked in with Dr Khan on Tuesday.", "Dr Khan is booked for you on Tuesday at 11:00.",
    "Tuesday at 11:00 is confirmed.",
])
def test_claims_about_the_booking_in_other_words_are_claims(sentence):
    assert Desk().cap.check_sentence(sentence) is not None


def test_after_a_move_or_a_confirmation_the_caller_is_booked():
    desk = with_booking()
    desk.run("find_booking", phone="03001234567", date="2027-01-05")
    desk.run("prepare_move", booking="evt-1", start="2027-01-05T11:40")
    desk.agree()
    assert desk.cap.check_sentence("You're now booked for Tuesday at 11:40.") is None
    desk = with_booking()
    desk.run("find_booking", phone="03001234567", date="2027-01-05")
    desk.run("confirm_booking", booking="evt-1")
    assert desk.cap.check_sentence("You're all set for 11:00 on Tuesday.") is None


@pytest.mark.parametrize("sentence", ["Dr Khan's 11:00 on Tuesday is now reserved for you.",
                                      "If you want anything else, just ask, you're all set."])
def test_reserved_and_a_far_condition_are_still_claims(sentence):
    assert Desk().cap.check_sentence(sentence) is not None


# --- the fourth re-review of 2027-01-02


@pytest.mark.parametrize("sentence", [
    "I'm sorry, 11:00 was just booked by someone else.", "Sorry, someone else just booked that time.",
    "That slot got booked while we were talking.", "Dr Khan is booked until 12:00, but 12:20 is free.",
    "10:00 and 10:20 are booked, but 10:40 is free.", "Dr Khan's Tuesday morning is booked, but the afternoon is free.",
    "Dr Sara Malik is scheduled on Tuesdays and Thursdays from five to nine.",
    "Dr Khan is scheduled to work Monday to Thursday.", "Let's get you all set up with an appointment.",
    "Tuesday mornings are reserved for check-ups.",
])
def test_true_sentences_the_fourth_re_review_found_are_said(sentence):
    assert Desk().cap.check_sentence(sentence) is None


@pytest.mark.parametrize("sentence", [
    "Your appointment is set for Tuesday at 11:00.", "I've put you down for Tuesday at 11:00.",
    "I've got you in with Dr Khan at 11:00.", "You're in for Tuesday at 11:00.", "I've pencilled you in for Tuesday.",
    "That's all sorted for Tuesday at 11:00.", "Your appointment is scheduled for Tuesday.",
    "I've reserved 11:00 for you.", "If that's all, you're booked for Tuesday at 11:00.",
    "When you come on Tuesday, you're booked with Dr Khan.", "You are booked for Tuesday.",
])
def test_other_ways_of_saying_booked_are_claims(sentence):
    assert Desk().cap.check_sentence(sentence) is not None


def test_the_agent_is_told_to_say_taken_not_booked():
    text = Desk().cap.instructions()
    assert '"taken"' in text and '"booked"' in text
