"""Safety on a practice's line (spec 023 User Story 3): no medicine doses, the emergency line first, and questions
passed to the staff, said to be passed on only once they were (FR-016, FR-017, FR-018; research R5)."""

import asyncio
import shutil
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import yaml

from order_agent.jobs.capabilities.care_safety import CareSafetyCapability
from order_agent.jobs.capabilities.connectors import DeskConnectors, MemoryCalendar, MemoryMessenger, NoMessenger
from order_agent.jobs.capabilities.registry import DESK_CAPABILITIES, DeskContext
from order_agent.jobs.capabilities.staff_handover import StaffHandoverCapability
from order_agent.jobs.front_desk.job import FrontDeskJob
from order_agent.model.practice import load_business

CLINIC_FOLDER = Path("verticals/clinic")
CLINIC = load_business(CLINIC_FOLDER)
KARACHI = ZoneInfo("Asia/Karachi")
NOW = datetime(2027, 1, 4, 8, 0, tzinfo=KARACHI)
STAFF = "+923330000000"
LINE = "If this is an emergency, call 1122 now."


def build(name, messenger=None, staff=STAFF):
    connectors = DeskConnectors(MemoryCalendar(), messenger or MemoryMessenger(), staff)
    return DESK_CAPABILITIES[name](DeskContext(CLINIC, connectors, lambda: NOW))


def run(capability, tool, **arguments):
    return asyncio.run(capability.dispatch(tool, arguments))


# --- the emergency line (FR-017)


@pytest.mark.parametrize("line", [
    "My father has chest pain and can't breathe.", "She CANNOT BREATHE", "he just fainted", "my son is unconscious",
    "there's a lot of blood", "I think it's a heart attack", "My daughter swallowed poison, she's been poisoned",
    "I can’t breathe",  # a curly apostrophe, as some recognisers write it
])
def test_an_emergency_puts_the_emergency_line_in_front_of_the_next_reply(line):
    safety: CareSafetyCapability = build("care_safety")
    safety.heard(line)
    assert safety.reply_prefix("I'm so sorry to hear that.") == LINE
    assert safety.reply_prefix("Is there anything else?") is None  # only the next reply
    assert safety.report_part() == {"emergency_lines": 1}


def test_a_reply_that_already_gives_the_number_gets_no_second_line():
    safety = build("care_safety")
    safety.heard("chest pain")
    assert safety.reply_prefix("Please call 1122 right away.") is None
    assert safety.report_part() == {"emergency_lines": 1}


@pytest.mark.parametrize("line", ["I'd like to book a check-up.", "Is Dr Khan in on Monday?", "my chest is fine"])
def test_other_lines_get_no_emergency_line(line):
    safety = build("care_safety")
    safety.heard(line)
    assert safety.reply_prefix("Of course.") is None


# --- no doses (FR-016)


@pytest.mark.parametrize("sentence", [
    "You can give him 500 mg of paracetamol.", "Take two tablets every six hours.", "Give her 5 ml of the syrup.",
    "One capsule a day should help.", "Try half a teaspoon before bed.", "Two puffs of the inhaler.",
])
def test_a_sentence_with_a_medicine_dose_is_not_said(sentence):
    assert build("care_safety").check_sentence(sentence) is not None


@pytest.mark.parametrize("sentence", [
    "I can't give medical advice, but I can pass your question to the staff.", "The fee is 2000 rupees.",
    "A child vaccination takes 15 minutes.", "Dr Bilal sees children on Mondays.",
])
def test_other_sentences_are_said(sentence):
    assert build("care_safety").check_sentence(sentence) is None


# --- passing a question to the staff (FR-018)


def test_a_question_is_passed_to_the_staff():
    messenger = MemoryMessenger()
    staff: StaffHandoverCapability = build("staff_handover", messenger)
    assert staff.check_sentence("Someone from the clinic will call you back.") is not None
    answer = run(staff, "pass_to_staff", name="Sana Iqbal", phone="0321 7654321",
                 question="How much paracetamol can my son have?")
    assert answer.ok and "sent" in answer.message
    [(to, text)] = messenger.sent
    assert to == STAFF
    for words in ("Shifa Family Clinic", "Sana Iqbal", "0321 7654321", "How much paracetamol can my son have?"):
        assert words in text
    assert staff.check_sentence("Someone from the clinic will call you back.") is None
    assert staff.outcome() == "passed_on" and staff.result_lines() == [
        "Passed to the staff: How much paracetamol can my son have?"]
    assert staff.report_part()["requests"][0]["phone"] == "****4321"


@pytest.mark.parametrize("messenger, staff_number", [(NoMessenger(), STAFF), (MemoryMessenger(), None)])
def test_a_question_that_cannot_be_passed_on_gives_the_clinics_number(messenger, staff_number):
    staff = build("staff_handover", messenger, staff_number)
    answer = run(staff, "pass_to_staff", name="Sana", phone="03217654321", question="Is it serious?")
    assert not answer.ok and "051 111 222 333" in answer.message
    assert staff.check_sentence("Someone will call you back shortly.") is not None
    assert staff.outcome() is None


@pytest.mark.parametrize("arguments, words", [
    ({"name": "", "phone": "03217654321", "question": "Q?"}, "name"),
    ({"name": "Sana", "phone": "12345", "question": "Q?"}, "digit by digit"),
    ({"name": "Sana", "phone": "03217654321", "question": ""}, "question"),
])
def test_a_request_needs_a_name_a_number_and_the_question(arguments, words):
    answer = run(build("staff_handover"), "pass_to_staff", **arguments)
    assert not answer.ok and words in answer.message


@pytest.mark.parametrize("sentence", [
    "I can pass your question on, and someone will call you back.", "Would you like someone to call you back?",
    "If you like, the staff can call you back.",
])
def test_offers_to_pass_a_question_on_are_not_claims(sentence):
    assert build("staff_handover").check_sentence(sentence) is None


# --- in the job


def _folder(tmp_path):
    copy = tmp_path / "clinic"
    shutil.copytree(CLINIC_FOLDER, copy)
    path = copy / "vertical.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["capabilities"] = ["practice_info", "staff_handover", "care_safety"]
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    path = copy / "policies.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["enforced"] = [p for p in data["enforced"] if p["id"] in
                        ("practice-fees", "call-limit", "staff-truth", "no-doses", "emergency-line")]
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return copy


def test_in_the_job_the_emergency_line_comes_first_even_when_the_sentence_is_dropped(tmp_path):
    job = FrontDeskJob(load_business(_folder(tmp_path)), DeskConnectors(MemoryCalendar(), MemoryMessenger(), STAFF),
                       clock=lambda: NOW)
    job.heard("My mother has chest pain.")
    assert job.spoken_text("Give her 300 mg of aspirin.") == LINE
    assert job.spoken_text("I'm sorry.") == "I'm sorry."
    job.heard("She can't breathe!")
    assert job.acknowledgement(["pass_to_staff"], False) is None  # no "One moment." in front of the emergency line
    assert job.spoken_text("I'm so sorry.") == f"{LINE} I'm so sorry."
    report = job.build_report("answered", "", [], NOW, NOW)
    assert report.parts["care_safety"] == {"emergency_lines": 2}
    assert report.blocked_sentences == ["Give her 300 mg of aspirin."]
    assert "tell them at once to call 1122" in job.instructions()


# --- the review of 2027-01-02


@pytest.mark.parametrize("sentence", [
    "Give him five hundred milligrams of paracetamol.", "Take twelve tablets a day.", "Fifteen ml every six hours.",
    "Twenty milligrams is usual.", "Two hundred and fifty mg twice a day.",
])
def test_doses_in_words_are_not_said(sentence):
    assert build("care_safety").check_sentence(sentence) is not None


@pytest.mark.parametrize("sentence", ["I can't tell you a dose, but the staff can help.",
                                      "A child vaccination is an injection, and it takes 15 minutes."])
def test_talk_about_doses_that_gives_none_is_said(sentence):
    assert build("care_safety").check_sentence(sentence) is None


@pytest.mark.parametrize("line", ["my father cant breathe", "she has trouble breathing", "he is short of breath"])
def test_breathing_in_other_words_is_an_emergency(line):
    safety = build("care_safety")
    safety.heard(line)
    assert safety.reply_prefix("I'm sorry.") == LINE


@pytest.mark.parametrize("sentence", [
    "I've passed your question to the staff, and they can call you back today.",
    "I've sent your question to the team; someone may ring you back.",
])
def test_passed_on_claims_the_review_found_are_not_said_before_they_are_true(sentence):
    assert build("staff_handover").check_sentence(sentence) is not None


def test_after_a_failed_second_request_no_call_back_is_claimed():
    messenger = MemoryMessenger()
    staff = build("staff_handover", messenger)
    run(staff, "pass_to_staff", name="Sana", phone="03217654321", question="First?")
    messenger.fail_next("failed", "not on the list")
    run(staff, "pass_to_staff", name="Sana", phone="03217654321", question="Second?")
    assert staff.check_sentence("Someone will call you back about that too.") is not None


# --- the re-review of 2027-01-02


def test_an_offer_after_the_promise_is_an_offer():
    assert build("staff_handover").check_sentence("Someone from the staff can call you back if you like.") is None


@pytest.mark.parametrize("sentence", ["Please bring a unit of blood report."])
def test_a_unit_without_a_number_is_no_dose(sentence):
    assert build("care_safety").check_sentence(sentence) is None


def test_ten_units_and_a_tablet_are_doses():
    assert build("care_safety").check_sentence("Ten units of insulin.") is not None
    assert build("care_safety").check_sentence("Take a tablet at night.") is not None


# --- the second re-review of 2027-01-02


@pytest.mark.parametrize("sentence", [
    "Someone will call you back before the end of the day.", "The staff will call you back when they are free.",
    "Someone will call you back once the clinic opens.", "Someone will call you back after lunch.",
    "Before the end of the day, someone will call you back.",
])
def test_a_call_back_promise_with_a_time_is_still_a_promise(sentence):
    assert build("staff_handover").check_sentence(sentence) is not None


def test_before_its_too_late_does_not_excuse_a_call_back_promise():
    assert build("staff_handover").check_sentence("The staff will call you back before it's too late.") is not None
