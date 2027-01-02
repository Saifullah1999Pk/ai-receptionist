"""Spec 025: the front desk offers the businesses in the shops folder beside the samples; one that is broken or not
finished is skipped and named for the admin, never stopping the others (FR-009, FR-010, SC-004); a caller's question
goes only to the business's own staff (FR-011, SC-003)."""

import shutil
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import yaml
from loguru import logger

from order_agent.jobs.capabilities.connectors import MemoryMessenger
from order_agent.jobs.registry import FRONT_DESK, TALK_TO_ORDER, CallRequest, JobRegistry

ROOT = Path(__file__).resolve().parent.parent
DENTIST = ROOT / "tests" / "fixtures" / "verticals" / "dentist"
NOW = datetime(2027, 1, 4, 9, 0, tzinfo=ZoneInfo("Asia/Karachi"))
SERVER_STAFF = "+923330000000"


def business_in(shops: Path, business_id: str, name: str = "Pearl Dental", change=None) -> Path:
    """A front desk in ``shops`` made from the dentist fixture, under another id and name."""
    folder = shops / business_id
    shutil.copytree(DENTIST, folder)
    for file in ("vertical.yaml", "practice.yaml"):
        path = folder / file
        text = path.read_text(encoding="utf-8").replace("test_dentist", business_id).replace("Bright Smile Dental", name)
        path.write_text(text, encoding="utf-8")
    if change is not None:
        path = folder / "practice.yaml"
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        change(data)
        path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return folder


def pizza_in(shops: Path, shop_id: str) -> Path:
    folder = shops / shop_id
    shutil.copytree(ROOT / "verticals" / "pizza", folder)
    for file in ("vertical.yaml", "menu.yaml"):
        path = folder / file
        path.write_text(path.read_text(encoding="utf-8").replace("demo_pizza", shop_id), encoding="utf-8")
    return folder


def registry(shops: Path) -> JobRegistry:
    return JobRegistry(ROOT / "restaurants", ROOT / "verticals", shops_dir=shops, clock=lambda: NOW)


def desk_choices(reg: JobRegistry) -> list[str]:
    return [c["id"] for c in reg.descriptor(FRONT_DESK).page_data()["choices"]]


def talk_choices(reg: JobRegistry) -> list[str]:
    return [c["id"] for c in reg.descriptor(TALK_TO_ORDER).page_data()["choices"]]


# --- offered beside the samples (FR-009)


def test_a_business_in_the_shops_folder_is_offered_beside_the_samples(tmp_path):
    business_in(tmp_path, "pearl_dental")
    assert desk_choices(registry(tmp_path)) == ["demo_clinic", "pearl_dental"]


def test_the_shops_folder_is_read_afresh(tmp_path):
    reg = registry(tmp_path)
    assert desk_choices(reg) == ["demo_clinic"]
    business_in(tmp_path, "pearl_dental")
    assert desk_choices(reg) == ["demo_clinic", "pearl_dental"]
    business = reg.descriptor(FRONT_DESK)
    request = business.parse_request({"job_id": FRONT_DESK, "choice_id": "pearl_dental"}, NOW)
    assert reg.create(request, NOW).practice.name == "Pearl Dental"


def test_a_change_to_a_business_is_used_by_the_next_call(tmp_path):
    folder = business_in(tmp_path, "pearl_dental")
    reg = registry(tmp_path)
    request = CallRequest(job_id=FRONT_DESK, choice_id="pearl_dental")
    before = reg.create(request, NOW).practice.providers[0].fee
    path = folder / "practice.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["providers"][0]["fee"] = int(before) + 500
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    assert reg.create(request, NOW).practice.providers[0].fee == before + 500


# --- broken or unfinished: skipped, named, never stopping the others (FR-009, SC-004)


def broken(data):
    data["services"][0]["providers"] = ["nobody"]


def unfinished(data):
    data.update(address="", providers=[], services=[])


def test_one_broken_business_among_three_leaves_the_other_two_offered(tmp_path):
    business_in(tmp_path, "pearl_dental")
    business_in(tmp_path, "broken_dental", change=broken)
    business_in(tmp_path, "zest_dental")
    reg = registry(tmp_path)
    reg.check()  # the agent still starts
    assert desk_choices(reg) == ["demo_clinic", "pearl_dental", "zest_dental"]
    problems = reg.shop_problems()
    assert list(problems) == ["broken_dental"] and "nobody" in problems["broken_dental"]


def test_an_unfinished_business_is_not_offered_and_is_named(tmp_path):
    business_in(tmp_path, "new_dental", change=unfinished)
    reg = registry(tmp_path)
    reg.check()
    assert desk_choices(reg) == ["demo_clinic"] and "new_dental" in reg.shop_problems()


def test_a_business_that_cannot_be_read_is_skipped(tmp_path):
    folder = business_in(tmp_path, "pearl_dental")
    (folder / "practice.yaml").write_bytes(b"\xff\xfe not utf-8")
    reg = registry(tmp_path)
    reg.check()
    assert desk_choices(reg) == ["demo_clinic"] and "pearl_dental" in reg.shop_problems()


def test_a_skipped_business_is_logged_once(tmp_path):
    business_in(tmp_path, "broken_dental", change=broken)
    reg = registry(tmp_path)
    lines: list[str] = []
    sink = logger.add(lines.append, format="{message}")
    try:
        for _ in range(3):
            desk_choices(reg)
    finally:
        logger.remove(sink)
    assert sum("broken_dental" in line for line in lines) == 1


def test_a_business_whose_id_a_sample_uses_is_skipped(tmp_path):
    shutil.copytree(ROOT / "verticals" / "clinic", tmp_path / "demo_clinic")
    reg = registry(tmp_path)
    assert desk_choices(reg) == ["demo_clinic"]
    assert "already used" in reg.shop_problems()["demo_clinic"]
    assert reg.create(CallRequest(job_id=FRONT_DESK, choice_id="demo_clinic"), NOW).business.folder.parent == ROOT / "verticals"


def test_a_broken_sample_still_stops_the_start(tmp_path):
    samples = tmp_path / "samples"
    shutil.copytree(ROOT / "verticals" / "clinic", samples / "clinic")
    path = samples / "clinic" / "practice.yaml"
    path.write_text(path.read_text(encoding="utf-8").replace("providers: [ayesha-khan]", "providers: [nobody]"),
                    encoding="utf-8")
    with pytest.raises(ValueError, match="nobody"):
        JobRegistry(ROOT / "restaurants", samples, shops_dir=tmp_path / "shops").check()


# --- the shops (menus) side ignores front desks (FR-010)


def test_the_menu_side_never_lists_a_front_desk_or_calls_it_broken(tmp_path):
    business_in(tmp_path, "pearl_dental")
    business_in(tmp_path, "broken_dental", change=broken)
    pizza_in(tmp_path, "corner_cafe")
    reg = registry(tmp_path)
    assert talk_choices(reg) == ["corner_cafe", "demo_pizza"]
    assert set(reg.shop_problems()) == {"broken_dental"}
    assert "pearl_dental" not in reg._talk.problems() and "broken_dental" not in reg._talk.problems()


def test_a_folder_naming_a_job_that_does_not_exist_is_named(tmp_path):
    folder = pizza_in(tmp_path, "odd_shop")
    path = folder / "vertical.yaml"
    path.write_text(path.read_text(encoding="utf-8") + "job: no_such_job\n", encoding="utf-8")
    reg = registry(tmp_path)
    reg.check()
    assert "no_such_job" in reg.shop_problems()["odd_shop"] and "odd_shop" not in talk_choices(reg)


# --- the staff's number (FR-011, SC-003)


def staff_of(reg: JobRegistry, business_id: str, view: dict) -> str | None:
    job = reg.create(CallRequest(job_id=FRONT_DESK, choice_id=business_id), NOW, view)
    handover = next(c for c in job.capabilities if type(c).__name__ == "StaffHandoverCapability")
    return handover.staff_number


def test_a_business_with_its_own_staff_number_uses_it(tmp_path):
    business_in(tmp_path, "pearl_dental", change=lambda d: d.update(staff_whatsapp="0301 7654321"))
    reg = registry(tmp_path)
    assert staff_of(reg, "pearl_dental", {"messenger": MemoryMessenger(), "staff_number": SERVER_STAFF}) == "+923017654321"


@pytest.mark.parametrize("sample_line", [True, False])
def test_a_shops_folder_business_without_a_number_never_gets_the_servers(tmp_path, sample_line):
    business_in(tmp_path, "pearl_dental", change=lambda d: d.update(sample=sample_line))
    reg = registry(tmp_path)
    assert staff_of(reg, "pearl_dental", {"messenger": MemoryMessenger(), "staff_number": SERVER_STAFF}) is None


def test_the_sample_clinic_keeps_the_servers_staff_number(tmp_path):
    reg = registry(tmp_path)
    assert staff_of(reg, "demo_clinic", {"messenger": MemoryMessenger(), "staff_number": SERVER_STAFF}) == SERVER_STAFF


async def test_a_question_to_a_business_without_a_number_sends_nothing_and_gives_its_phone(tmp_path):
    business_in(tmp_path, "pearl_dental")
    reg = registry(tmp_path)
    messenger = MemoryMessenger()
    job = reg.create(CallRequest(job_id=FRONT_DESK, choice_id="pearl_dental"), NOW,
                     {"messenger": messenger, "staff_number": SERVER_STAFF})
    handover = next(c for c in job.capabilities if type(c).__name__ == "StaffHandoverCapability")
    outcome = await handover.dispatch("pass_to_staff", {"name": "Ali Raza", "phone": "0300 1234567", "question": "Is it open?"})
    assert messenger.sent == []
    assert "042 000 111 222" in outcome.message


# --- the review of 2027-01-02: ids are unique across both kinds of sample


def test_a_hand_made_shop_named_as_a_sample_front_desk_is_skipped(tmp_path):
    pizza_in(tmp_path, "demo_clinic")
    reg = registry(tmp_path)
    assert "demo_clinic" not in talk_choices(reg) and "already used" in reg.shop_problems()["demo_clinic"]


def test_a_hand_made_front_desk_named_as_a_sample_shop_is_skipped(tmp_path):
    business_in(tmp_path, "demo_pizza")
    reg = registry(tmp_path)
    assert "demo_pizza" not in desk_choices(reg) and "already used" in reg.shop_problems()["demo_pizza"]


def test_a_zone_that_is_no_file_name_is_a_plain_practice_error(tmp_path):
    from order_agent.model.practice import PracticeError, load_business
    folder = business_in(tmp_path, "pearl_dental", change=lambda d: d.update(timezone="Asia/Kar*chi"))
    with pytest.raises(PracticeError, match="time zone"):
        load_business(folder)
