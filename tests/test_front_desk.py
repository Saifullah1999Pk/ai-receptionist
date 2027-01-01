"""The front desk job (spec 023): whatever capabilities a business folder lists, with the rules about the whole call,
its words and its report. By text, with in-memory connectors (FR-022)."""

import asyncio
import shutil
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import yaml

from order_agent.jobs.capabilities.connectors import DeskConnectors, MemoryCalendar, MemoryMessenger
from order_agent.jobs.front_desk.job import JOB_ENFORCES, FrontDeskJob
from order_agent.model.practice import load_business

CLINIC = Path("verticals/clinic")
KARACHI = ZoneInfo("Asia/Karachi")
NOW = datetime(2027, 1, 4, 8, 0, tzinfo=KARACHI)  # Monday 08:00
INFO_ONLY = ["practice-fees", "call-limit"]


def folder(tmp_path: Path, capabilities=("practice_info",), enforced=INFO_ONLY, source: Path = CLINIC) -> Path:
    copy = tmp_path / source.name
    shutil.copytree(source, copy)
    for name, change in (("vertical.yaml", lambda d: d.update(capabilities=list(capabilities))),
                         ("policies.yaml", lambda d: d.update(enforced=[p for p in d["enforced"] if p["id"] in enforced]))):
        path = copy / name
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        change(data)
        path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return copy


def desk(business_folder: Path, now: datetime = NOW, **connectors) -> FrontDeskJob:
    parts = {"calendar": MemoryCalendar(), "messenger": MemoryMessenger(), "staff_number": "+923330000000", **connectors}
    return FrontDeskJob(load_business(business_folder), DeskConnectors(**parts), clock=lambda: now)


def run(j, tool, **arguments):
    return asyncio.run(j.dispatch(tool, arguments))


@pytest.fixture
def info(tmp_path) -> FrontDeskJob:
    return desk(folder(tmp_path))


# --- what it is made of


def test_it_is_made_of_the_folders_capabilities_and_its_own_tool(info):
    assert info.job_id == "front_desk" and info.role == "answering"
    assert [s.name for s in info.tool_specs()] == ["practice_info", "end_call"]
    assert info.max_call_secs == 360
    assert {"call-limit", "practice-fees"} == JOB_ENFORCES


def test_it_greets_as_the_clinics_automated_assistant(info):
    assert info.opening.wait_secs == 0
    assert info.opening.line == "Hello, this is Shifa Family Clinic's automated assistant. How can I help you?"


def test_an_unknown_capability_stops_it_from_starting(tmp_path):
    with pytest.raises(ValueError, match="capabilities that do not exist: massage"):
        desk(folder(tmp_path, capabilities=("practice_info", "massage")))


def test_an_enforced_rule_nobody_checks_stops_it_from_starting(tmp_path):
    with pytest.raises(ValueError, match="enforced policies that no code checks: .*clear-yes"):
        desk(folder(tmp_path, enforced=INFO_ONLY + ["clear-yes"]))


def test_the_instructions_hold_the_rules_the_date_and_each_capability(info):
    text = info.instructions()
    assert "Shifa Family Clinic" in text and "Monday 4 January 2027, 08:00" in text
    assert "Never give medical advice" in text  # a guidance rule
    assert "practice_info" in text  # the capability's own words
    assert "automated assistant" in text


# --- User Story 1: answers from the folder


def test_a_doctors_days_hours_and_fee(info):
    answer = run(info, "practice_info", query="When is Dr Khan in and what's her fee?")
    assert answer.ok
    assert "Dr Ayesha Khan" in answer.message and "Monday to Thursday 10:00-14:00" in answer.message
    assert "2000 PKR" in answer.message


def test_a_doctor_on_several_days(info):
    text = run(info, "practice_info", query="Dr Bilal").message
    assert "Monday, Wednesday and Friday 16:00-20:00; Saturday 10:00-13:00" in text


def test_a_doctor_the_clinic_does_not_have(info):
    answer = run(info, "practice_info", query="dermatologist")
    assert answer.ok and answer.message.startswith("No doctor or service at Shifa Family Clinic fits 'dermatologist'")
    assert "Dr Ayesha Khan" in answer.message and "PKR" not in answer.message.split("doctors are:")[0]


@pytest.mark.parametrize("query, words", [
    ("address", ["House 12, Street 5, F-8/3, Islamabad"]),
    ("where are you", ["House 12"]),
    ("phone number", ["051 111 222 333"]),
    ("timings", ["Monday to Friday 09:00-21:00", "Saturday 10:00-14:00", "any time"]),
    ("doctors", ["Dr Ayesha Khan", "Dr Bilal Ahmed", "Dr Sara Malik"]),
    ("services", ["Child vaccination", "15 minutes", "1000 PKR"]),
    ("vaccination", ["Child vaccination", "Dr Bilal Ahmed", "1000 PKR"]),
    ("fees", ["2000 PKR", "2500 PKR", "3000 PKR", "1000 PKR"]),
])
def test_the_practices_facts(info, query, words):
    text = run(info, "practice_info", query=query).message
    assert all(word in text for word in words), text


def test_something_the_folder_does_not_say_is_unknown(info):
    text = run(info, "practice_info", query="parking").message
    assert "not in Shifa Family Clinic's information" in text and "staff" in text


def test_practice_info_needs_a_query(info):
    assert not run(info, "practice_info").ok


# --- the fee guard (FR-006, research R4)


@pytest.mark.parametrize("sentence", [
    "Dr Khan's fee is 2000 rupees.",
    "It costs two thousand five hundred rupees.",
    "The fee is Rs 2,000 for a 20 minute visit.",
    "You're booked for 11:30 on Tuesday, and the fee is 2000 rupees.",
    "At eleven thirty, the fee is two thousand rupees.",
    "Your number is 0 3 0 0, 1 2 3, 4 5 6 7.",
    "The visit on 5 January 2027 costs 3000 PKR.",
    "She sees patients from 10 to 2.",
])
def test_sentences_with_the_folders_fees_or_no_money_are_said(info, sentence):
    assert info.spoken_text(sentence) == sentence


@pytest.mark.parametrize("sentence", [
    "The fee is 5000 rupees.",
    "It costs 1,200.",
    "That will be fifteen hundred rupees.",
    "A check-up costs Rs 750.",
])
def test_a_money_sentence_with_any_other_amount_is_not_said(info, sentence):
    assert info.spoken_text(sentence) == ""
    assert info.build_report("answered", "", [], NOW, NOW).blocked_sentences == [sentence]


# --- the end


def test_the_patient_ends_the_call_after_the_closing_line(info):
    ended = []
    info.bind(lambda outcome, reason: ended.append((outcome, reason)) or True)
    assert not run(info, "end_call", reason="done").ok  # nobody said goodbye
    info.heard("Okay, thank you, bye.")
    refused = run(info, "end_call", reason="goodbye")
    assert not refused.ok and "Thank you for calling Shifa Family Clinic. Goodbye!" in refused.message
    info.said("Thank you for calling Shifa Family Clinic. Goodbye!")
    line = next(o for o in info.once_lines() if o.text.startswith("Thank you"))
    assert line.on_said() is True and ended == [("answered", "the closing line was said")]


def test_the_time_limit_ends_the_call(info):
    ended = []
    info.bind(lambda outcome, reason: ended.append(outcome) or True)
    line = next(o for o in info.once_lines() if o.text == info.time_limit_line)
    assert "6 minute" in info.time_limit_line and line.on_said() is True and ended == ["time_limit"]


def test_the_report(info):
    run(info, "practice_info", query="Dr Khan")
    run(info, "no_such_tool")
    report = info.build_report("answered", "the patient said goodbye", [], NOW, NOW)
    assert report.outcome == "answered" and report.business_id == "demo_clinic"
    assert report.parts["practice_info"] == {"lookups": ["Dr Khan"]}
    assert [r.tool for r in report.refused] == ["no_such_tool"]
    assert info.summary(report).startswith("The front desk call for Shifa Family Clinic ended (answered)")
    assert info.result_message(report)["type"] == "call_result"


# --- User Story 5: the registry, and another business with no code


from order_agent.jobs.capabilities.connectors import NoMessenger  # noqa: E402
from order_agent.jobs.registry import FRONT_DESK, JobRegistry  # noqa: E402

FIXTURES = Path("tests/fixtures/verticals")


def test_the_call_page_offers_the_front_desk_with_each_business():
    registry = JobRegistry(verticals_dir=Path("verticals"))
    assert [d.job_id for d in registry.descriptors()][-1] == FRONT_DESK
    entry = next(e for e in registry.page_data(NOW.replace(tzinfo=None)) if e["job_id"] == FRONT_DESK)
    assert entry["fields"] == [] and entry["defaults"] == {"demo_clinic": {}}
    [choice] = entry["choices"]
    assert (choice["id"], choice["name"], choice["subtitle"]) == ("demo_clinic", "Shifa Family Clinic", "clinic")
    assert choice["label"]  # a made-up business
    doctors, services = choice["sections"]
    assert doctors["name"] == "Doctors" and doctors["items"][0] == {
        "name": "Dr Ayesha Khan, general physician: Monday to Thursday 10:00-14:00", "price_pkr": "2000"}
    assert services["items"][2] == {"name": "Child vaccination (15 minutes)", "price_pkr": "1000"}
    assert services["items"][0] == {"name": "General consultation (20 minutes)", "price_pkr": "2000"}
    facts = {f["label"]: f["value"] for f in choice["facts"]}
    assert facts["Address"].startswith("House 12") and facts["Phone"] == "051 111 222 333"


def test_a_call_request_names_a_business_and_nothing_else():
    registry = JobRegistry(verticals_dir=Path("verticals"))
    request = registry.parse_request({"job_id": FRONT_DESK, "choice_id": "demo_clinic", "fields": {}})
    assert (request.job_id, request.choice_id) == (FRONT_DESK, "demo_clinic")
    with pytest.raises(ValueError, match="unknown business"):
        registry.parse_request({"job_id": FRONT_DESK, "choice_id": "nowhere"})
    with pytest.raises(ValueError, match="takes no fields"):
        registry.parse_request({"job_id": FRONT_DESK, "choice_id": "demo_clinic", "fields": {"x": 1}})


def test_the_job_uses_the_heads_connectors_or_else_stand_ins_kept_for_the_servers_life():
    registry = JobRegistry(verticals_dir=Path("verticals"))
    request = registry.parse_request({"job_id": FRONT_DESK, "choice_id": "demo_clinic"})
    given = DeskConnectors(MemoryCalendar(), MemoryMessenger(), "+923330000000")
    job = registry.create(request, NOW, {"connectors": given})
    assert isinstance(job, FrontDeskJob) and job.capabilities[1].calendar is given.calendar
    first, second = registry.create(request, NOW), registry.create(request, NOW)
    assert first.capabilities[1].calendar is second.capabilities[1].calendar  # one calendar for the server's life
    assert isinstance(first.capabilities[1].messenger, NoMessenger)


def test_at_start_every_business_folder_must_make_its_job(tmp_path):
    JobRegistry(verticals_dir=Path("verticals")).check()
    JobRegistry(verticals_dir=FIXTURES).check()
    broken = folder(tmp_path, capabilities=("practice_info", "massage"))
    with pytest.raises(ValueError, match="massage"):
        JobRegistry(verticals_dir=broken.parent).check()


def test_a_folder_naming_a_job_that_does_not_exist_stops_the_start(tmp_path):
    copy = folder(tmp_path)
    path = copy / "vertical.yaml"
    path.write_text(path.read_text(encoding="utf-8").replace("job: front_desk", "job: tea_party"), encoding="utf-8")
    with pytest.raises(ValueError, match="tea_party"):
        JobRegistry(verticals_dir=copy.parent).check()


def test_a_dentist_from_files_alone_answers_and_books():
    """SC-003: a second business, only files in tests/fixtures/verticals/dentist, runs on the same code."""
    registry = JobRegistry(verticals_dir=FIXTURES, clock=lambda: NOW)
    entry = next(e for e in registry.page_data(NOW.replace(tzinfo=None)) if e["job_id"] == FRONT_DESK)
    assert [c["id"] for c in entry["choices"]] == ["test_dentist"] and entry["choices"][0]["sections"][0]["name"] == "Dentists"
    calendar, messenger = MemoryCalendar(), MemoryMessenger()
    request = registry.parse_request({"job_id": FRONT_DESK, "choice_id": "test_dentist"})
    job = registry.create(request, NOW, {"connectors": DeskConnectors(calendar, messenger, None)})
    assert "Bright Smile Dental" in job.opening.line and "dentist" in job.instructions()
    assert "1500 PKR" in run(job, "practice_info", query="Dr Omar").message
    times = run(job, "free_times", service="scaling", date="2027-01-05")  # Tuesday
    assert times.ok and "12:30" in times.message
    assert run(job, "prepare_booking", service="scaling", provider="Dr Omar Farooq", start="2027-01-05T12:30",
               name="Hamza", phone="0333 1112222").ok
    read = run(job, "read_back")
    job.said(job.capabilities[1].read_back_text, spoken=False)
    job.heard("Yes, please.")
    saved = run(job, "save")
    assert read.ok and saved.ok, saved.message
    [event] = calendar.events.values()
    assert (event.business_id, event.provider_id, event.service_id) == ("test_dentist", "omar-farooq", "scaling")
    assert "Bright Smile Dental" in messenger.sent[0][1]
    assert job.spoken_text("You're booked.") == "You're booked."  # true now
    report = job.build_report("booked", "", [], NOW, NOW)
    assert report.parts["appointments"]["changes"][0]["kind"] == "new"


def test_a_head_may_give_only_some_connectors():
    registry = JobRegistry(verticals_dir=Path("verticals"))
    request = registry.parse_request({"job_id": FRONT_DESK, "choice_id": "demo_clinic"})
    messenger = MemoryMessenger()
    job = registry.create(request, NOW, {"messenger": messenger, "staff_number": "+923330000000"})
    appointments, staff = job.capabilities[1], job.capabilities[2]
    assert appointments.messenger is messenger and staff.staff_number == "+923330000000"
    assert isinstance(appointments.calendar, MemoryCalendar)
    assert registry.create(request, NOW, {}).capabilities[1].calendar is appointments.calendar


@pytest.mark.parametrize("sentence", ["Dr Khan's fee is 2050.", "The fee is 1950.", "The fee is 2,100.",
                                      "The cost is 2099."])
def test_a_fee_that_looks_like_a_year_is_still_judged(info, sentence):
    assert info.spoken_text(sentence) == ""


def test_a_year_next_to_a_month_is_not_a_fee(info):
    assert info.spoken_text("The visit on 5 January 2027 costs 3000 PKR.") != ""


def test_refused_calls_in_the_report_hold_no_full_number_or_name(info):
    run(info, "no_such_tool", name="Ali Raza", phone="0300 1234567")
    [refused] = info.build_report("answered", "", [], NOW, NOW).refused
    assert refused.arguments == {"name": "(given)", "phone": "****4567"}


def test_a_year_after_valid_for_is_not_a_fee(info):
    assert info.spoken_text("The fee is 2000 rupees, valid for 2027.") != ""


@pytest.mark.parametrize("sentence", ["Dr Khan charges a fee of 2050.",
                                      "The price of 1999 is wrong.", "The fee for 2027 is 2000 rupees."])  # "is for 2100" has no money word: not judged
def test_of_and_for_do_not_make_a_fee_a_year(info, sentence):
    """The second re-review of 2027-01-02: "a fee of 2050" is money; "the fee for 2027" is dropped, the safe side."""
    assert info.spoken_text(sentence) == ""
