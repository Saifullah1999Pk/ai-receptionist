"""A shop's list of websites that may use its widget (spec 024 FR-001, FR-007): the addresses made plain and checked,
read with the rest of the shop, and asked for by the web head through the job registry."""

import shutil
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from order_agent.jobs.registry import FRONT_DESK, TALK_TO_ORDER, JobRegistry
from order_agent.model.practice import PracticeError, load_business
from order_agent.model.sites import MAX_SITES, Sites, canonical_origin
from order_agent.model.vertical import VerticalError, load_vertical

PIZZA = Path("verticals/pizza")


@pytest.mark.parametrize("given, origin", [
    ("https://pizza.example.com", "https://pizza.example.com"),
    ("https://Pizza.Example.com/", "https://pizza.example.com"),
    ("  https://pizza.example.com:8443  ", "https://pizza.example.com:8443"),
    ("http://localhost:8000", "http://localhost:8000"),
    ("http://localhost", "http://localhost"),
    ("http://127.0.0.1:5500", "http://127.0.0.1:5500"),
    ("https://xn--pizza-9ua.pk", "https://xn--pizza-9ua.pk"),
])
def test_an_origin_is_made_plain(given, origin):
    assert canonical_origin(given) == origin


@pytest.mark.parametrize("given, why", [
    ("http://pizza.example.com", "https"),
    ("https://pizza.example.com/menu", "no path"),
    ("https://pizza.example.com?x=1", "no path"),
    ("pizza.example.com", "https://"),
    ("ftp://pizza.example.com", "https"),
    ("https://", "a website"),
    ("https://user:pass@pizza.example.com", "no user"),
    ("https://pizza .example.com", "a website"),
    ("https://pizza.example.com:99999", "port"),
    ("", "a website"),
])
def test_what_is_not_a_website_origin_is_refused_with_why(given, why):
    with pytest.raises(ValueError, match=why):
        canonical_origin(given)


def test_a_list_is_plain_without_doubles_and_not_too_long():
    sites = Sites(allowed_sites=["https://A.example.com/", "https://a.example.com", "http://localhost:8000"])
    assert sites.allowed_sites == ("https://a.example.com", "http://localhost:8000")
    with pytest.raises(ValidationError, match="at most 20"):
        Sites(allowed_sites=[f"https://s{n}.example.com" for n in range(MAX_SITES + 1)])
    with pytest.raises(ValidationError, match="Extra inputs"):
        Sites.model_validate({"allowed_sites": [], "extra": 1})


def shop(tmp_path: Path, sites_text: str | None) -> Path:
    folder = tmp_path / "pizza"
    shutil.copytree(PIZZA, folder)
    if sites_text is not None:
        (folder / "sites.yaml").write_text(sites_text, encoding="utf-8")
    return folder


def test_a_shop_without_a_list_works_only_on_our_pages():
    assert load_vertical(PIZZA).allowed_sites == ()


def test_a_shops_list_is_read_with_the_shop(tmp_path):
    folder = shop(tmp_path, yaml.safe_dump({"allowed_sites": ["https://Pizza.example.com/"]}))
    assert load_vertical(folder).allowed_sites == ("https://pizza.example.com",)


@pytest.mark.parametrize("text, message", [
    ("allowed_sites: [http://pizza.example.com]\n", "pizza/sites.yaml: allowed_sites: .*https only"),
    ("allowed_sites: nope\n", "pizza/sites.yaml: allowed_sites"),
    ("[1, 2]\n", "pizza/sites.yaml: must hold fields"),
])
def test_a_broken_list_is_a_broken_shop_naming_the_file(tmp_path, text, message):
    with pytest.raises(VerticalError, match=message):
        load_vertical(shop(tmp_path, text))


# --- through the registry (T002)


def registry(tmp_path: Path) -> tuple[JobRegistry, Path]:
    shops = tmp_path / "shops"
    folder = shops / "pizza"
    shutil.copytree(PIZZA, folder)
    for name in ("vertical.yaml", "menu.yaml"):  # a shop of its own: another id
        path = folder / name
        path.write_text(path.read_text(encoding="utf-8").replace("demo_pizza", "my_pizza"), encoding="utf-8")
    return JobRegistry(verticals_dir=Path("verticals"), shops_dir=shops), folder


def test_the_registry_gives_a_shops_list_and_any_listed_origin(tmp_path):
    reg, folder = registry(tmp_path)
    assert reg.call_sites(TALK_TO_ORDER, "my_pizza") == () and reg.call_sites(TALK_TO_ORDER, "demo_pizza") == ()
    (folder / "sites.yaml").write_text("allowed_sites: [https://pizza.example.com]\n", encoding="utf-8")
    assert reg.call_sites(TALK_TO_ORDER, "my_pizza") == ("https://pizza.example.com",)  # the next call sees it (FR-007)
    assert reg.any_call_site("https://pizza.example.com")
    assert not reg.any_call_site("https://other.example.com") and not reg.any_call_site("not an origin")
    assert reg.call_sites(TALK_TO_ORDER, "nowhere") == ()


# --- the review of 2027-01-02


@pytest.mark.parametrize("given, origin", [
    ("https://pizza.example.com:443", "https://pizza.example.com"),  # a browser never sends the default port
    ("http://localhost:80", "http://localhost"),
    ("https://bäckerei.de", "https://xn--bckerei-5wa.de"),  # as the browser sends it in Origin
])
def test_default_ports_and_non_english_names_are_written_as_browsers_send_them(given, origin):
    assert canonical_origin(given) == origin


def test_the_registry_compares_the_browsers_origin_exactly(tmp_path):
    reg, folder = registry(tmp_path)
    (folder / "sites.yaml").write_text("allowed_sites: [https://pizza.example.com]\n", encoding="utf-8")
    assert reg.any_call_site("https://pizza.example.com")
    for near in ("https://pizza.example.com/", "https://PIZZA.example.com", " https://pizza.example.com",
                 "https://pizza.example.com?", "https://pizza.example.com:443"):
        assert not reg.any_call_site(near), near


@pytest.mark.parametrize("given", ["https://faß.de", "https://ς.example.com", "https://a\u200db.com", "https://a\u200cb.com"])
def test_names_the_old_and_new_rules_write_differently_are_asked_for_in_xn_form(given):
    """The re-review of 2027-01-02: Python's idna codec and browsers differ on these; refuse, do not store wrongly."""
    with pytest.raises(ValueError, match="xn--"):
        canonical_origin(given)


# --- spec 026: a front desk's list


DENTIST = Path("tests/fixtures/verticals/dentist")


def desk_registry(tmp_path: Path) -> tuple[JobRegistry, Path, Path]:
    reg, pizza = registry(tmp_path)
    folder = tmp_path / "shops" / "pearl_dental"
    shutil.copytree(DENTIST, folder)
    for name in ("vertical.yaml", "practice.yaml"):
        path = folder / name
        path.write_text(path.read_text(encoding="utf-8").replace("test_dentist", "pearl_dental"), encoding="utf-8")
    return reg, pizza, folder


def test_a_front_desk_reads_its_list_with_its_folder(tmp_path):
    _, _, folder = desk_registry(tmp_path)
    assert load_business(folder).allowed_sites == ()
    (folder / "sites.yaml").write_text("allowed_sites: [https://Clinic.Example.com/]\n", encoding="utf-8")
    assert load_business(folder).allowed_sites == ("https://clinic.example.com",)
    (folder / "sites.yaml").write_text("allowed_sites: [ftp://clinic.example.com]\n", encoding="utf-8")
    with pytest.raises(PracticeError, match="sites.yaml"):
        load_business(folder)


def test_the_registry_gives_each_jobs_own_list(tmp_path):
    reg, pizza, desk = desk_registry(tmp_path)
    (pizza / "sites.yaml").write_text("allowed_sites: [https://pizza.example.com]\n", encoding="utf-8")
    assert reg.call_sites(FRONT_DESK, "pearl_dental") == ()
    (desk / "sites.yaml").write_text("allowed_sites: [https://clinic.example.com]\n", encoding="utf-8")
    assert reg.call_sites(FRONT_DESK, "pearl_dental") == ("https://clinic.example.com",)  # the next call sees it
    assert reg.call_sites(TALK_TO_ORDER, "pearl_dental") == () and reg.call_sites(FRONT_DESK, "my_pizza") == ()
    assert reg.call_sites(TALK_TO_ORDER, "my_pizza") == ("https://pizza.example.com",)
    assert reg.call_sites("help_line", "my_pizza") == () and reg.call_sites(FRONT_DESK, "nowhere") == ()
    assert reg.any_call_site("https://clinic.example.com") and reg.any_call_site("https://pizza.example.com")
    assert not reg.any_call_site("https://other.example.com")


def test_a_broken_front_desk_list_skips_only_that_business(tmp_path):
    reg, _, desk = desk_registry(tmp_path)
    (desk / "sites.yaml").write_text("allowed_sites: [nonsense]\n", encoding="utf-8")
    assert reg.call_sites(FRONT_DESK, "pearl_dental") == () and "pearl_dental" in reg.shop_problems()
    assert not reg.any_call_site("nonsense")
