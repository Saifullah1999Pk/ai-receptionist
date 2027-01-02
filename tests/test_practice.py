"""A business folder's header and a practice's details and policies, read and checked (spec 023 FR-001, FR-002,
FR-004; data-model.md)."""

import shutil
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import yaml

from order_agent.model.package import PackageError, read_header
from order_agent.model.practice import PracticeError, list_businesses, load_business, missing_parts
from order_agent.model.vertical import list_verticals

CLINIC = Path("verticals/clinic")
DENTIST = Path("tests/fixtures/verticals/dentist")
KARACHI = ZoneInfo("Asia/Karachi")


def copy_of(tmp_path: Path, source: Path = CLINIC) -> Path:
    folder = tmp_path / source.name
    shutil.copytree(source, folder)
    return folder


def edit(folder: Path, name: str, change) -> None:
    path = folder / name
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


# --- the header


def test_the_header_names_the_job_and_pizza_defaults_to_talk_to_order():
    clinic, pizza = read_header(CLINIC), read_header(Path("verticals/pizza"))
    assert (clinic.id, clinic.kind, clinic.job) == ("demo_clinic", "clinic", "front_desk")
    assert clinic.capabilities == ("practice_info", "appointments", "staff_handover", "care_safety")
    assert (pizza.id, pizza.job) == ("demo_pizza", "talk_to_order")


def test_a_header_without_capabilities_is_refused(tmp_path):
    folder = copy_of(tmp_path)
    edit(folder, "vertical.yaml", lambda d: d.update(capabilities=[]))
    with pytest.raises(PackageError, match="clinic/vertical.yaml: capabilities"):
        read_header(folder)


def test_list_verticals_keeps_only_talk_to_order_packages():
    assert [v.id for v in list_verticals(Path("verticals"))] == ["demo_pizza"]
    assert [v.id for v in list_verticals(Path("tests/fixtures/verticals"))] == ["demo_bakery"]


def test_list_businesses_finds_the_front_desk_folders():
    assert [b.id for b in list_businesses(Path("verticals"))] == ["demo_clinic"]
    assert [b.id for b in list_businesses(Path("tests/fixtures/verticals"))] == ["test_dentist"]


# --- the clinic


def test_the_clinic_loads():
    clinic = load_business(CLINIC)
    practice = clinic.practice
    assert (clinic.id, clinic.kind, clinic.job) == ("demo_clinic", "clinic", "front_desk")
    assert practice.name == "Shifa Family Clinic" and practice.sample and practice.currency == "PKR"
    assert practice.zone == KARACHI and practice.emergency.number == "1122"
    khan = practice.provider("ayesha-khan")
    assert khan.fee == Decimal(2000) and khan.hours["mon"] == ((time(10), time(14)),)
    assert practice.service("vaccination").fee == Decimal(1000) and practice.service("consultation").fee is None
    assert practice.fee_of("consultation", "ayesha-khan") == Decimal(2000)
    assert practice.fee_of("follow-up", "sara-malik") == Decimal(1000)
    assert practice.fees() == {Decimal(2000), Decimal(2500), Decimal(3000), Decimal(1000)}
    assert clinic.policies.limits.max_call_minutes == 6 and clinic.policies.limits.answer_seconds == 10
    assert "emergency-line" in clinic.policies.enforced_ids()
    assert practice.booking.notice_minutes == 60 and practice.booking.days_ahead == 14


def test_the_dentist_loads_from_files_alone():
    dentist = load_business(DENTIST)
    assert dentist.kind == "dentist" and dentist.practice.provider("omar-farooq").fee == Decimal(1500)
    assert dentist.capabilities == load_business(CLINIC).capabilities


def test_doctors_and_services_are_found_by_the_words_people_use():
    practice = load_business(CLINIC).practice
    assert [d.id for d in practice.find_providers("Dr Khan")] == ["ayesha-khan"]
    assert [d.id for d in practice.find_providers("doctor bilal")] == ["bilal-ahmed"]
    assert [d.id for d in practice.find_providers("the gynaecologist")] == ["sara-malik"]
    assert practice.find_providers("Dr Smith") == []
    assert [s.id for s in practice.find_services("vaccination")] == ["vaccination"]
    assert [s.id for s in practice.find_services("a follow up")] == ["follow-up"]
    assert practice.provider("Dr Khan").id == "ayesha-khan"  # an id or a unique name
    assert practice.provider("nobody") is None


def test_a_doctors_working_hours_on_a_day_are_in_the_practices_zone():
    practice = load_business(CLINIC).practice
    monday = date(2027, 1, 4)
    assert practice.working_hours("ayesha-khan", monday) == [
        (datetime(2027, 1, 4, 10, tzinfo=KARACHI), datetime(2027, 1, 4, 14, tzinfo=KARACHI))]
    assert practice.working_hours("sara-malik", monday) == []


def test_the_desk_hours_say_when_it_is_staffed():
    practice = load_business(CLINIC).practice
    assert practice.desk_open(datetime(2027, 1, 4, 9, 30, tzinfo=KARACHI))
    assert not practice.desk_open(datetime(2027, 1, 4, 22, 0, tzinfo=KARACHI))
    assert not practice.desk_open(datetime(2027, 1, 3, 12, 0, tzinfo=KARACHI))  # Sunday


# --- mistakes are refused with the file and field named


@pytest.mark.parametrize("change, message", [
    (lambda d: d.update(colour="blue"), "practice.yaml: colour: not a known field"),
    (lambda d: d.update(timezone="Mars/Olympus"), "practice.yaml: timezone"),
    (lambda d: d.update(currency="rupees"), "practice.yaml: currency"),
    (lambda d: d["services"][0].update(providers=["dr-nobody"]), "consultation names a provider that does not exist: dr-nobody"),
    (lambda d: d["providers"].append(dict(d["providers"][0])), "the provider id ayesha-khan is used twice"),
    (lambda d: d["providers"][0]["hours"].update(mon=["10:00-14:00", "13:00-15:00"]), "overlap"),
    (lambda d: d["providers"][0]["hours"].update(mon=["14:00-10:00"]), "ends before it starts"),
    (lambda d: d["providers"][0]["hours"].update(someday=["10:00-14:00"]), "someday"),
    (lambda d: d["providers"][0]["hours"].update(mon=["ten to two"]), "ten to two"),
    (lambda d: d["providers"][0].update(fee=0), "fee"),
    (lambda d: d["services"][0].update(minutes=3), "minutes"),
    (lambda d: d["emergency"].update(words=[]), "emergency.words"),
    (lambda d: d.update(id="other_clinic"), "id 'other_clinic' is not the package's id 'demo_clinic'"),
])
def test_a_wrong_practice_file_is_refused_plainly(tmp_path, change, message):
    folder = copy_of(tmp_path)
    edit(folder, "practice.yaml", change)
    with pytest.raises(PracticeError, match=message):
        load_business(folder)


def test_a_missing_details_file_is_refused(tmp_path):
    folder = copy_of(tmp_path)
    (folder / "practice.yaml").unlink()
    with pytest.raises(PracticeError, match="clinic/practice.yaml: the file does not exist"):
        load_business(folder)


def test_a_policies_file_without_limits_is_refused(tmp_path):
    folder = copy_of(tmp_path)
    edit(folder, "policies.yaml", lambda d: d.pop("limits"))
    with pytest.raises(PracticeError, match="policies.yaml: limits"):
        load_business(folder)


def test_a_policy_id_used_twice_is_refused(tmp_path):
    folder = copy_of(tmp_path)
    edit(folder, "policies.yaml", lambda d: d["guidance"].append({"id": "tone", "rule": "Again."}))
    with pytest.raises(PracticeError, match="tone is used twice"):
        load_business(folder)


# --- spec 025: the staff's number and what an unfinished practice still needs


def test_a_practice_without_a_staff_number_has_none():
    assert load_business(CLINIC).practice.staff_whatsapp is None


@pytest.mark.parametrize("given", ["0300 1234567", "+92 300 1234567", "923001234567", "3001234567"])
def test_the_staff_number_is_kept_in_one_form(tmp_path, given):
    folder = copy_of(tmp_path)
    edit(folder, "practice.yaml", lambda d: d.update(staff_whatsapp=given))
    assert load_business(folder).practice.staff_whatsapp == "+923001234567"


@pytest.mark.parametrize("given", ["051 111 222 333", "12345", "not a number", 3001234567])
def test_a_staff_number_that_is_not_a_pakistani_mobile_is_refused(tmp_path, given):
    folder = copy_of(tmp_path)
    edit(folder, "practice.yaml", lambda d: d.update(staff_whatsapp=given))
    with pytest.raises(PracticeError, match="staff_whatsapp"):
        load_business(folder)


def test_missing_parts_names_only_what_an_unfinished_practice_lacks():
    full = yaml.safe_load((CLINIC / "practice.yaml").read_text(encoding="utf-8"))
    assert missing_parts(full) == []
    empty = {"id": "x", "name": "X", "address": "", "phone": "  ", "providers": [], "services": []}
    assert missing_parts(empty) == ["an address", "a phone number", "a provider", "a service"]
    assert missing_parts({**full, "services": None}) == ["a service"]
    assert missing_parts({**full, "address": None, "providers": "nonsense"}) == ["an address", "a provider"]
