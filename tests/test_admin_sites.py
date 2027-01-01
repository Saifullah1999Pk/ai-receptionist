"""Spec 024 User Story 3: the admin keeps each shop's list of websites in the admin panel; owners see it; samples'
lists are not changed there; the next call start uses a change (FR-006, FR-007, SC-004)."""

from pathlib import Path

import pytest
import yaml

from order_agent.shops.store import ShopStore, StoreError
from test_admin_web import ADMIN, _app, _menu, _shop_with_owner, _signed_in

ROOT = Path(__file__).resolve().parent.parent
LISTED = "https://corner.example.com"


def store_with_a_shop(tmp_path: Path) -> ShopStore:
    store = ShopStore(tmp_path / "shops", ROOT / "verticals", ROOT / "standard" / "policies.yaml")
    store.create("corner_cafe", "Corner Cafe", "PKR", "Asia/Karachi")
    return store


def test_a_new_shop_has_no_websites(tmp_path):
    assert store_with_a_shop(tmp_path).read("corner_cafe").sites == []


def test_the_admin_saves_a_shops_websites(tmp_path):
    store = store_with_a_shop(tmp_path)
    saved = store.save_sites("corner_cafe", ["https://Corner.example.com/", "http://localhost:8000"], admin=True)
    assert saved == ["https://corner.example.com", "http://localhost:8000"]
    assert store.read("corner_cafe").sites == saved
    on_disk = yaml.safe_load((tmp_path / "shops" / "corner_cafe" / "sites.yaml").read_text(encoding="utf-8"))
    assert on_disk == {"allowed_sites": saved}
    assert store.save_sites("corner_cafe", [], admin=True) == [] and store.read("corner_cafe").sites == []


def test_an_owner_cannot_change_the_list(tmp_path):
    store = store_with_a_shop(tmp_path)
    with pytest.raises(StoreError, match="Only the admin"):
        store.save_sites("corner_cafe", [LISTED], admin=False)
    assert store.read("corner_cafe").sites == []


def test_a_samples_list_is_not_changed_here(tmp_path):
    store = store_with_a_shop(tmp_path)
    with pytest.raises(StoreError, match="sample"):
        store.save_sites("demo_pizza", [LISTED], admin=True)
    assert store.read("demo_pizza").sites == []


@pytest.mark.parametrize("sites, why", [
    (["http://corner.example.com"], "https only"), (["https://corner.example.com/menu"], "no path"),
    (["corner.example.com"], "website origin"), ("https://corner.example.com", "a list"), ([7], "website origin"),
    ([f"https://s{n}.example.com" for n in range(21)], "at most 20"),
])
def test_a_wrong_list_is_refused_with_why_and_nothing_is_written(tmp_path, sites, why):
    store = store_with_a_shop(tmp_path)
    store.save_sites("corner_cafe", [LISTED], admin=True)
    with pytest.raises(StoreError, match=why):
        store.save_sites("corner_cafe", sites, admin=True)
    assert store.read("corner_cafe").sites == [LISTED]


# --- on the web


def _sites(client, shop_id="corner_cafe", sites=None):
    return client.post(f"/api/admin/shops/{shop_id}/sites", json={"sites": sites if sites is not None else [LISTED]})


def test_the_admin_sets_a_list_and_the_next_start_from_that_site_is_allowed(tmp_path):
    client, _ = _app(tmp_path)
    _signed_in(client)
    _shop_with_owner(client)
    view = client.get("/api/admin/shops/corner_cafe").json()
    assert client.post("/api/admin/shops/corner_cafe", json={"edit": _menu(), "version": view["version"]}).status_code == 200
    start = {"job_id": "talk_to_order", "choice_id": "corner_cafe"}
    before = client.post("/api/livekit/join", json=start, headers={"origin": LISTED})
    assert before.status_code == 403
    saved = _sites(client)
    assert saved.status_code == 200 and saved.json() == {"sites": [LISTED]}
    assert client.get("/api/admin/shops/corner_cafe").json()["sites"] == [LISTED]
    after = client.post("/api/livekit/join", json=start, headers={"origin": LISTED})
    assert after.status_code != 403 and after.headers["access-control-allow-origin"] == LISTED  # SC-004
    assert _sites(client, sites=[]).status_code == 200
    assert client.post("/api/livekit/join", json=start, headers={"origin": LISTED}).status_code == 403


def test_a_wrong_address_is_refused_with_the_reason(tmp_path):
    client, _ = _app(tmp_path)
    _signed_in(client)
    _shop_with_owner(client)
    refused = _sites(client, sites=["http://corner.example.com"])
    assert refused.status_code == 422 and "https only" in refused.json()["message"]  # as a refused menu save


def test_an_owner_sees_the_list_and_cannot_change_it(tmp_path):
    client, _ = _app(tmp_path)
    _signed_in(client)
    password = _shop_with_owner(client)
    _sites(client)
    client.post("/api/admin/logout", json={})
    _signed_in(client, {"user": "sara.k", "password": password})
    assert client.get("/api/admin/shops/corner_cafe").json()["sites"] == [LISTED]
    assert _sites(client, sites=["https://mine.example.com"]).status_code == 403
    client.post("/api/admin/logout", json={})
    _signed_in(client, ADMIN)
    assert client.get("/api/admin/shops/corner_cafe").json()["sites"] == [LISTED]


def test_another_website_cannot_change_a_list(tmp_path):
    client, _ = _app(tmp_path)
    _signed_in(client)
    _shop_with_owner(client)
    response = client.post("/api/admin/shops/corner_cafe/sites", json={"sites": [LISTED]},
                           headers={"origin": "https://corner.example.com"})
    assert response.status_code == 403
