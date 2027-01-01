"""Spec 021: the shops folder. The registry offers its shops beside the samples, and one that fails never stops the others
(FR-001, FR-008)."""

import shutil
from pathlib import Path

import pytest

from order_agent.jobs.registry import TALK_TO_ORDER, JobRegistry

ROOT = Path(__file__).resolve().parent.parent


def copy_sample(shops: Path, shop_id: str, name: str = "Corner Cafe") -> Path:
    """A shop in ``shops`` made from the pizza sample, under another id and name."""
    folder = shops / shop_id
    shutil.copytree(ROOT / "verticals" / "pizza", folder)
    for file in ("vertical.yaml", "menu.yaml"):
        path = folder / file
        text = path.read_text(encoding="utf-8").replace("demo_pizza", shop_id).replace("Demo Pizza", name)
        path.write_text(text, encoding="utf-8")
    return folder


def _choices(registry: JobRegistry) -> list[str]:
    return [c["id"] for c in registry.descriptor(TALK_TO_ORDER).page_data()["choices"]]


def test_the_shops_folder_is_offered_beside_the_samples(tmp_path):
    copy_sample(tmp_path, "corner_cafe")
    registry = JobRegistry(ROOT / "restaurants", ROOT / "verticals", shops_dir=tmp_path)
    assert _choices(registry) == ["corner_cafe", "demo_pizza"]
    assert registry.talk_to_order_shop("corner_cafe").catalogue.name == "Corner Cafe"
    registry.check()  # a good shop passes the start check


def test_a_missing_shops_folder_is_no_shops(tmp_path):
    registry = JobRegistry(ROOT / "restaurants", ROOT / "verticals", shops_dir=tmp_path / "none")
    assert _choices(registry) == ["demo_pizza"] and registry.shop_problems() == {}


def test_a_broken_shop_is_skipped_and_named_the_others_work(tmp_path):
    copy_sample(tmp_path, "corner_cafe")
    broken = copy_sample(tmp_path, "broken_shop")
    (broken / "menu.yaml").write_text("id: broken_shop\nname: Broken\nsections: nonsense\n", encoding="utf-8")
    registry = JobRegistry(ROOT / "restaurants", ROOT / "verticals", shops_dir=tmp_path)
    assert _choices(registry) == ["corner_cafe", "demo_pizza"]
    registry.check()  # the agent still starts
    problems = registry.shop_problems()
    assert list(problems) == ["broken_shop"] and "menu.yaml" in problems["broken_shop"]
    with pytest.raises(ValueError, match="unknown shop"):
        registry.talk_to_order_shop("broken_shop")


def test_a_shop_whose_id_is_taken_is_skipped(tmp_path):
    copy_sample(tmp_path, "demo_pizza")  # the sample's own id
    registry = JobRegistry(ROOT / "restaurants", ROOT / "verticals", shops_dir=tmp_path)
    assert _choices(registry) == ["demo_pizza"]
    assert registry.talk_to_order_shop("demo_pizza").folder == ROOT / "verticals" / "pizza"
    assert "already" in registry.shop_problems()["demo_pizza"]


def test_a_broken_sample_still_stops_the_start(tmp_path):
    samples = tmp_path / "verticals"
    copy_sample(samples, "bad")
    (samples / "bad" / "menu.yaml").write_text("id: bad\n", encoding="utf-8")
    with pytest.raises(ValueError):
        JobRegistry(ROOT / "restaurants", samples, shops_dir=tmp_path / "shops").check()


def test_the_shops_folder_defaults_to_the_setting(tmp_path, monkeypatch):
    copy_sample(tmp_path, "corner_cafe")
    monkeypatch.setenv("ORDER_AGENT_SHOPS_DIR", str(tmp_path))
    assert "corner_cafe" in _choices(JobRegistry(ROOT / "restaurants", ROOT / "verticals"))


# --- the store the admin panel edits (T003, T005)

from order_agent.shops.store import ShopStore, Stale, StoreError  # noqa: E402

SAMPLES = ROOT / "verticals"
STANDARD = ROOT / "standard" / "policies.yaml"


def _store(tmp_path: Path) -> ShopStore:
    return ShopStore(tmp_path / "shops", SAMPLES, STANDARD)


def _edit(**details) -> dict:
    return {
        "details": {"name": "Corner Cafe", "fees": {"delivery": 100, "tax": "included"}, "minimum_order": 500,
                    "delivery_minutes": 40, "delivery_areas": ["Old Town"], "opening_hours": {"from": "10:00", "to": "22:00"},
                    "payment": "Cash on delivery", **details},
        "sections": [{"name": "Drinks", "items": [{"name": "Green Tea", "price": 150},
                                                  {"name": "Lassi", "sizes": {"small": 200, "large": 320}}]}],
        "toppings": [],
    }


def _draft(store: ShopStore) -> str:
    return store.read("corner_cafe").version


def _files(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


def test_a_new_shop_is_made_with_the_standard_policies_and_needs_a_menu(tmp_path):
    store = _store(tmp_path)
    view = store.create("corner_cafe", "Corner Cafe", "PKR", "Asia/Karachi")
    folder = tmp_path / "shops" / "corner_cafe"
    assert (folder / "vertical.yaml").is_file() and (folder / "policies.yaml").read_bytes() == STANDARD.read_bytes()
    assert view.sections == [] and view.version and view.editable and view.details["name"] == "Corner Cafe"
    entry = next(e for e in store.entries() if e.id == "corner_cafe")
    assert entry.name == "Corner Cafe" and entry.editable and "menu" in entry.error
    assert "corner_cafe" not in [s.id for s in JobRegistry(ROOT / "restaurants", SAMPLES, shops_dir=tmp_path / "shops")._talk._shops()]
    assert not list((tmp_path / "shops").glob(".staging/*"))  # nothing left half made


@pytest.mark.parametrize("shop_id, name, currency, zone, reason", [
    ("demo_pizza", "Again", "PKR", "Asia/Karachi", "already"),
    ("Bad-Id", "Shop", "PKR", "Asia/Karachi", "lowercase"),
    ("../escape", "Shop", "PKR", "Asia/Karachi", "lowercase"),
    ("shop_two", "", "PKR", "Asia/Karachi", "name"),
    ("shop_two", "x" * 81, "PKR", "Asia/Karachi", "name"),
    ("shop_two", "Shop", "rupees", "Asia/Karachi", "currency"),
    ("shop_two", "Shop", "PKR", "Mars/Olympus", "time zone"),
])
def test_a_shop_that_cannot_be_made_is_refused_with_why(tmp_path, shop_id, name, currency, zone, reason):
    store = _store(tmp_path)
    with pytest.raises(StoreError, match=reason):
        store.create(shop_id, name, currency, zone)
    assert not (tmp_path / "shops" / shop_id.replace("../", "")).exists()


def test_a_taken_folder_id_is_refused(tmp_path):
    store = _store(tmp_path)
    store.create("corner_cafe", "Corner Cafe", "PKR", "Asia/Karachi")
    with pytest.raises(StoreError, match="already"):
        store.create("corner_cafe", "Another", "PKR", "Asia/Karachi")


def test_a_saved_menu_is_the_one_the_agent_uses(tmp_path):
    store = _store(tmp_path)
    store.create("corner_cafe", "Corner Cafe", "PKR", "Asia/Karachi")
    created = store.read("corner_cafe")
    version = store.save("corner_cafe", _edit(), created.version, admin=False)
    view = store.read("corner_cafe")
    assert view.version == version != created.version
    items = view.sections[0]["items"]
    assert [i["id"] for i in items] == ["green-tea", "lassi"]  # made from the names
    shop = JobRegistry(ROOT / "restaurants", SAMPLES, shops_dir=tmp_path / "shops").talk_to_order_shop("corner_cafe")
    assert shop.catalogue.item("green-tea").price == 150 and shop.catalogue.minimum_order == 500
    assert shop.catalogue.sample is False and shop.catalogue.opening_hours.opens.hour == 10


def test_a_rename_or_a_new_price_keeps_the_id(tmp_path):
    store = _store(tmp_path)
    store.create("corner_cafe", "Corner Cafe", "PKR", "Asia/Karachi")
    version = store.save("corner_cafe", _edit(), _draft(store), admin=False)
    edit = _edit()
    edit["sections"][0]["items"][0] = {"id": "green-tea", "name": "Jasmine Green Tea", "price": 180}
    edit["sections"][0]["items"].append({"name": "Green Tea"})  # a new item named like the old one: a new id
    edit["sections"][0]["items"][2]["price"] = 120
    store.save("corner_cafe", edit, version, admin=False)
    ids = [i["id"] for i in store.read("corner_cafe").sections[0]["items"]]
    assert ids == ["green-tea", "lassi", "green-tea-2"]


@pytest.mark.parametrize("change, reason", [
    (lambda e: e["sections"][0]["items"][0].pop("price"), "price"),
    (lambda e: e["sections"][0]["items"][0].update(price=0), "more than 0"),
    (lambda e: e["sections"][0]["items"][1].update(id="green-tea"), "twice"),
    (lambda e: e["sections"][0]["items"][0].update(id="Not An Id"), "lowercase"),
    (lambda e: e["sections"][0].update(items=[]), "items"),
    (lambda e: e.update(sections=[]), "section"),
    (lambda e: e["details"].update(opening_hours={"from": "25:00", "to": "22:00"}), "time"),
    (lambda e: e["sections"][0]["items"][0].update(toppings=True), "toppings"),
])
def test_a_menu_the_agent_could_not_use_is_refused_and_nothing_changes(tmp_path, change, reason):
    store = _store(tmp_path)
    store.create("corner_cafe", "Corner Cafe", "PKR", "Asia/Karachi")
    version = store.save("corner_cafe", _edit(), _draft(store), admin=False)
    before = _files(tmp_path / "shops" / "corner_cafe")
    edit = _edit()
    edit["sections"][0]["items"][0]["id"] = "green-tea"
    edit["sections"][0]["items"][1]["id"] = "lassi"
    change(edit)
    with pytest.raises(StoreError, match=reason):
        store.save("corner_cafe", edit, version, admin=False)
    assert _files(tmp_path / "shops" / "corner_cafe") == before
    assert not list((tmp_path / "shops").glob(".staging/*"))


def test_a_stale_save_is_refused(tmp_path):
    store = _store(tmp_path)
    store.create("corner_cafe", "Corner Cafe", "PKR", "Asia/Karachi")
    first = store.save("corner_cafe", _edit(), _draft(store), admin=False)
    store.save("corner_cafe", _edit(name="Corner Cafe 2"), first, admin=False)
    before = _files(tmp_path / "shops" / "corner_cafe")
    with pytest.raises(Stale, match="changed"):
        store.save("corner_cafe", _edit(name="Old tab"), first, admin=False)
    assert _files(tmp_path / "shops" / "corner_cafe") == before


def test_only_the_admin_changes_the_currency_time_zone_and_limits(tmp_path):
    store = _store(tmp_path)
    store.create("corner_cafe", "Corner Cafe", "PKR", "Asia/Karachi")
    version = store.save("corner_cafe", _edit(), _draft(store), admin=False)
    for extra in ({"currency": "USD"}, {"timezone": "Asia/Dubai"}, {"limits": {"max_quantity_per_item": 5}}):
        with pytest.raises(StoreError, match="admin"):
            store.save("corner_cafe", {**_edit(), **extra}, version, admin=False)
    same = {**_edit(), "currency": "PKR", "timezone": "Asia/Karachi"}  # sent unchanged: fine
    version = store.save("corner_cafe", same, version, admin=False)
    version = store.save("corner_cafe", {**_edit(), "timezone": "Asia/Dubai", "limits": {"max_quantity_per_item": 5}},
                         version, admin=True)
    view = store.read("corner_cafe")
    assert view.timezone == "Asia/Dubai" and view.limits["max_quantity_per_item"] == 5


def test_the_last_ten_menus_are_kept_and_one_comes_back(tmp_path):
    store = _store(tmp_path)
    store.create("corner_cafe", "Corner Cafe", "PKR", "Asia/Karachi")
    version = _draft(store)
    for n in range(12):
        version = store.save("corner_cafe", _edit(minimum_order=100 + n), version, admin=False)
    history = store.history("corner_cafe")
    assert len(history) == 10 and history[0]["name"] > history[-1]["name"]  # newest first
    oldest = history[-1]["name"]
    store.restore("corner_cafe", oldest, version, admin=False)
    assert store.read("corner_cafe").details["minimum_order"] == 101
    with pytest.raises(StoreError):
        store.restore("corner_cafe", "../../etc/passwd", store.read("corner_cafe").version, admin=False)


def test_the_sample_is_read_only(tmp_path):
    store = _store(tmp_path)
    view = store.read("demo_pizza")
    assert not view.editable and view.sections
    with pytest.raises(StoreError, match="sample"):
        store.save("demo_pizza", _edit(), view.version, admin=True)


@pytest.mark.parametrize("shop_id", ["../verticals/pizza", "nowhere", "a/b", ""])
def test_an_unknown_or_unsafe_id_is_not_found(tmp_path, shop_id):
    with pytest.raises(StoreError, match="no such shop"):
        _store(tmp_path).read(shop_id)
