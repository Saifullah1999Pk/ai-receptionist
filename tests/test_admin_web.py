"""Spec 021: the admin panel on the web app (contracts/admin-api.md): sign in, shops, menus, history, owners; and no
one else gets in (User Story 3, FR-004 to FR-006)."""

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from order_agent.config import Settings
from order_agent.heads.livekit.admin import SESSION_COOKIE, AdminPanel
from order_agent.heads.livekit.web import LiveKitCalls, register_livekit
from order_agent.jobs.registry import JobRegistry

ROOT = Path(__file__).resolve().parent.parent
ADMIN = {"user": "admin", "password": "the-admins-long-password"}
SECRET = "k" * 40


def _app(tmp_path: Path, **settings) -> tuple[TestClient, AdminPanel]:
    shops = tmp_path / "shops"
    values = {"shops_dir": shops, "admin_user": ADMIN["user"], "admin_password": ADMIN["password"],
              "session_secret": SECRET, "phones_path": Path("no-such-phones.yaml"), **settings}
    panel = AdminPanel(lambda: Settings(**values), samples=ROOT / "verticals",
                       standard_policies=ROOT / "standard" / "policies.yaml")
    app = FastAPI()
    calls = LiveKitCalls(lambda: Settings(**values), JobRegistry(ROOT / "restaurants", ROOT / "verticals", shops_dir=shops))
    register_livekit(app, calls=calls, admin=panel)
    return TestClient(app, follow_redirects=False), panel


def _signed_in(client: TestClient, who: dict = ADMIN) -> TestClient:
    response = client.post("/api/admin/login", json=who)
    assert response.status_code == 200, response.text
    return client


def _menu() -> dict:
    return {
        "details": {"name": "Corner Cafe", "fees": {"delivery": 100, "tax": "included"}, "minimum_order": 500,
                    "delivery_minutes": 40, "delivery_areas": [], "opening_hours": {"from": "10:00", "to": "22:00"},
                    "payment": ""},
        "sections": [{"name": "Drinks", "items": [{"name": "Green Tea", "price": 150}]}],
        "toppings": [],
    }


def _shop_with_owner(client: TestClient) -> str:
    assert client.post("/api/admin/shops", json={"id": "corner_cafe", "name": "Corner Cafe", "currency": "PKR",
                                                 "timezone": "Asia/Karachi"}).status_code == 201
    made = client.post("/api/admin/shops/corner_cafe/owners", json={"user": "sara.k"})
    assert made.status_code == 201
    return made.json()["password"]


def test_the_page_and_its_files(tmp_path):
    client, _ = _app(tmp_path)
    page = client.get("/admin")
    assert page.status_code == 200 and page.headers["content-type"].startswith("text/html")
    assert "/admin-files/admin.js" in page.text
    for name, kind in (("admin.js", "text/javascript"), ("admin.css", "text/css")):
        assert client.get(f"/admin-files/{name}").headers["content-type"].startswith(kind)
    assert client.get("/admin-files/../admin.py").status_code == 404


def test_the_admin_makes_a_shop_and_an_owner_then_the_owner_fills_the_menu(tmp_path):
    client, _ = _app(tmp_path)
    _signed_in(client)
    assert client.get("/api/admin/me").json() == {"user": "admin", "role": "admin", "shop": None}
    one_time = _shop_with_owner(client)
    listed = {s["id"]: s for s in client.get("/api/admin/shops").json()}
    assert listed["corner_cafe"]["editable"] and "menu" in listed["corner_cafe"]["error"]
    assert not listed["demo_pizza"]["editable"]
    assert client.get("/api/admin/shops/corner_cafe/owners").json() == ["sara.k"]
    client.post("/api/admin/logout", json={})
    assert client.get("/api/admin/me").status_code == 401

    _signed_in(client, {"user": "sara.k", "password": one_time})
    assert [s["id"] for s in client.get("/api/admin/shops").json()] == ["corner_cafe"]
    view = client.get("/api/admin/shops/corner_cafe").json()
    saved = client.post("/api/admin/shops/corner_cafe", json={"edit": _menu(), "version": view["version"]})
    assert saved.status_code == 200, saved.text
    menu = client.get("/api/admin/shops/corner_cafe").json()
    assert menu["sections"][0]["items"][0]["id"] == "green-tea" and menu["version"] == saved.json()["version"]
    assert client.get("/api/shop/corner_cafe").status_code == 200  # the shop page's API offers it now
    assert client.get("/api/admin/shops/corner_cafe/history").json()[0]["name"].startswith("menu-")


def test_a_refused_save_says_why_and_a_stale_one_asks_to_reload(tmp_path):
    client, _ = _app(tmp_path)
    _signed_in(client)
    _shop_with_owner(client)
    version = client.get("/api/admin/shops/corner_cafe").json()["version"]
    bad = _menu()
    bad["sections"][0]["items"][0]["price"] = 0
    refused = client.post("/api/admin/shops/corner_cafe", json={"edit": bad, "version": version})
    assert refused.status_code == 422 and "more than 0" in refused.json()["message"]
    assert client.post("/api/admin/shops/corner_cafe", json={"edit": _menu(), "version": version}).status_code == 200
    stale = client.post("/api/admin/shops/corner_cafe", json={"edit": _menu(), "version": version})
    assert stale.status_code == 409 and "Reload" in stale.json()["message"]


def test_no_session_no_access(tmp_path):
    client, _ = _app(tmp_path)
    for method, path in (("get", "/api/admin/me"), ("get", "/api/admin/shops"), ("get", "/api/admin/shops/demo_pizza"),
                         ("post", "/api/admin/shops"), ("post", "/api/admin/shops/demo_pizza"),
                         ("get", "/api/admin/shops/demo_pizza/owners"), ("post", "/api/admin/password")):
        response = getattr(client, method)(path, **({"json": {}} if method == "post" else {}))
        assert response.status_code == 401, (method, path)


def test_an_owner_cannot_reach_another_shop_or_the_admins_actions(tmp_path):
    client, _ = _app(tmp_path)
    _signed_in(client)
    one_time = _shop_with_owner(client)
    client.post("/api/admin/shops", json={"id": "tea_house", "name": "Tea House", "currency": "PKR",
                                          "timezone": "Asia/Karachi"})
    client.post("/api/admin/logout", json={})
    _signed_in(client, {"user": "sara.k", "password": one_time})
    assert client.get("/api/admin/shops/tea_house").status_code == 404
    assert client.get("/api/admin/shops/demo_pizza").status_code == 404
    assert client.post("/api/admin/shops/tea_house", json={"edit": _menu(), "version": "x"}).status_code == 404
    assert client.post("/api/admin/shops", json={"id": "mine", "name": "Mine", "currency": "PKR",
                                                 "timezone": "Asia/Karachi"}).status_code == 403
    assert client.get("/api/admin/shops/corner_cafe/owners").status_code == 403
    assert client.post("/api/admin/shops/corner_cafe/owners", json={"user": "friend"}).status_code == 403


def test_a_change_from_another_site_or_not_json_is_refused(tmp_path):
    client, _ = _app(tmp_path)
    _signed_in(client)
    other = client.post("/api/admin/shops", json={"id": "x_shop", "name": "X", "currency": "PKR",
                                                  "timezone": "Asia/Karachi"}, headers={"origin": "https://evil.example"})
    assert other.status_code == 403
    form = client.post("/api/admin/shops", content=b"id=x_shop", headers={"content-type": "application/x-www-form-urlencoded"})
    assert form.status_code == 415
    assert client.post("/api/admin/login", json=ADMIN, headers={"origin": "https://evil.example"}).status_code == 403


def test_the_session_cookie_is_http_only_strict_and_holds_no_secret(tmp_path):
    client, _ = _app(tmp_path)
    response = client.post("/api/admin/login", json=ADMIN)
    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{SESSION_COOKIE}=") and "HttpOnly" in cookie and "SameSite=Strict" in cookie
    assert "Secure" not in cookie  # plain http here; over https (x-forwarded-proto) it is Secure
    assert ADMIN["password"] not in cookie and SECRET not in cookie
    secure = client.post("/api/admin/login", json=ADMIN, headers={"x-forwarded-proto": "https"})
    assert "Secure" in secure.headers["set-cookie"]


def test_a_wrong_sign_in_says_nothing_about_which_part_and_five_pause_it(tmp_path):
    client, _ = _app(tmp_path)
    wrong_user = client.post("/api/admin/login", json={"user": "nobody", "password": "whatever-it-is"})
    wrong_password = client.post("/api/admin/login", json={"user": "admin", "password": "not-the-password"})
    assert wrong_user.status_code == wrong_password.status_code == 401
    assert wrong_user.json() == wrong_password.json()
    for _ in range(4):
        client.post("/api/admin/login", json={"user": "admin", "password": "not-the-password"})
    paused = client.post("/api/admin/login", json=ADMIN)
    assert paused.status_code == 429


def test_a_changed_password_ends_older_sessions(tmp_path):
    client, _ = _app(tmp_path)
    _signed_in(client)
    one_time = _shop_with_owner(client)
    client.post("/api/admin/logout", json={})
    _signed_in(client, {"user": "sara.k", "password": one_time})
    other, _ = TestClient(client.app), None
    _signed_in(other, {"user": "sara.k", "password": one_time})
    changed = client.post("/api/admin/password", json={"current": one_time, "new": "sara-s-new-password"})
    assert changed.status_code == 200, changed.text
    assert other.get("/api/admin/me").status_code == 401  # the old stamp
    assert client.get("/api/admin/me").status_code == 200  # this session gets the new one


def test_a_removed_owner_is_signed_out(tmp_path):
    client, _ = _app(tmp_path)
    _signed_in(client)
    one_time = _shop_with_owner(client)
    owner = TestClient(client.app)
    _signed_in(owner, {"user": "sara.k", "password": one_time})
    assert client.delete("/api/admin/shops/corner_cafe/owners/sara.k").status_code == 200
    assert owner.get("/api/admin/me").status_code == 401


@pytest.mark.parametrize("missing", ["admin_user", "admin_password", "session_secret"])
def test_without_the_admin_settings_the_panel_is_not_set_up(tmp_path, missing):
    client, _ = _app(tmp_path, **{missing: None})
    response = client.post("/api/admin/login", json=ADMIN)
    assert response.status_code == 503 and response.json()["error"] == "not_set_up"
    assert client.get("/admin").status_code == 200  # the page says so itself


def test_no_answer_holds_a_password_hash_or_secret(tmp_path):
    client, _ = _app(tmp_path)
    _signed_in(client)
    one_time = _shop_with_owner(client)
    texts = [client.get(p).text for p in ("/api/admin/me", "/api/admin/shops", "/api/admin/shops/corner_cafe",
                                          "/api/admin/shops/corner_cafe/owners", "/api/admin/shops/corner_cafe/history")]
    for text in texts:
        assert "scrypt$" not in text and SECRET not in text and ADMIN["password"] not in text and one_time not in text


# --- the review (2027-01-01)

def test_an_owner_cannot_read_or_restore_another_shops_history(tmp_path):
    client, _ = _app(tmp_path)
    _signed_in(client)
    one_time = _shop_with_owner(client)
    client.post("/api/admin/shops", json={"id": "tea_house", "name": "Tea House", "currency": "PKR", "timezone": "Asia/Karachi"})
    client.post("/api/admin/logout", json={})
    _signed_in(client, {"user": "sara.k", "password": one_time})
    assert client.get("/api/admin/shops/tea_house/history").status_code == 404
    assert client.post("/api/admin/shops/tea_house/restore", json={"name": "menu-x.yaml", "version": "x"}).status_code == 404


def test_another_site_cannot_read_either(tmp_path):
    client, _ = _app(tmp_path)
    _signed_in(client)
    for path in ("/api/admin/shops", "/api/admin/me", "/api/admin/shops/demo_pizza"):
        assert client.get(path, headers={"origin": "https://evil.example"}).status_code == 403, path
    assert client.get("/api/admin/shops").status_code == 200  # our own page sends no Origin on a GET


def test_deeply_nested_json_is_refused_plainly(tmp_path):
    client, _ = _app(tmp_path)
    response = client.post("/api/admin/login", content=b"[" * 100000, headers={"content-type": "application/json"})
    assert response.status_code == 400


def test_a_shop_id_with_a_newline_is_refused(tmp_path):
    client, _ = _app(tmp_path)
    _signed_in(client)
    response = client.post("/api/admin/shops", json={"id": "nl\n", "name": "X", "currency": "PKR", "timezone": "Asia/Karachi"})
    assert response.status_code == 422


def test_misses_are_counted_per_address_behind_our_proxy(tmp_path):
    client, _ = _app(tmp_path)
    proxied = TestClient(client.app, client=("127.0.0.1", 50000))
    for _ in range(5):
        proxied.post("/api/admin/login", json={"user": "admin", "password": "not-the-password"},
                     headers={"x-forwarded-for": "198.51.100.7"})
    paused = proxied.post("/api/admin/login", json=ADMIN, headers={"x-forwarded-for": "198.51.100.7"})
    assert paused.status_code == 429
    other = proxied.post("/api/admin/login", json=ADMIN, headers={"x-forwarded-for": "203.0.113.9"})
    assert other.status_code == 200, other.text


def test_a_forwarded_address_from_elsewhere_is_not_believed(tmp_path):
    client, _ = _app(tmp_path)
    for i in range(5):  # a client not on this machine names a new address each time
        client.post("/api/admin/login", json={"user": "admin", "password": "not-the-password"},
                    headers={"x-forwarded-for": f"198.51.100.{i}"})
    assert client.post("/api/admin/login", json=ADMIN).status_code == 429


def test_a_flood_of_sign_ins_is_answered_at_once_not_queued(tmp_path, monkeypatch):
    import asyncio
    import time

    import httpx

    from order_agent.shops.accounts import Accounts

    client, _ = _app(tmp_path)
    real_check = Accounts.check

    def slow_check(self, *args, **kwargs):
        time.sleep(0.2)
        return real_check(self, *args, **kwargs)

    monkeypatch.setattr(Accounts, "check", slow_check)

    async def flood() -> list[int]:
        transport = httpx.ASGITransport(app=client.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as http:
            answers = await asyncio.gather(*(
                http.post("/api/admin/login", json={"user": f"nobody{i}", "password": "whatever-it-is"})
                for i in range(20)))
        return [a.status_code for a in answers]

    codes = asyncio.run(flood())
    assert codes.count(429) >= 8, codes  # two run, ten wait, the rest are told at once
    assert set(codes) <= {401, 429}, codes


def test_one_address_flooding_sign_ins_does_not_turn_the_admin_away(tmp_path, monkeypatch):
    import asyncio
    import time

    import httpx

    from order_agent.shops.accounts import Accounts

    client, _ = _app(tmp_path)
    real_check = Accounts.check

    def slow_check(self, *args, **kwargs):
        time.sleep(0.2)
        return real_check(self, *args, **kwargs)

    monkeypatch.setattr(Accounts, "check", slow_check)

    async def flood_and_admin() -> tuple[list[int], int]:
        transport = httpx.ASGITransport(app=client.app, client=("127.0.0.1", 50000))  # behind our proxy
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as http:
            flood = [http.post("/api/admin/login", json={"user": f"nobody{i}", "password": "whatever-it-is"},
                               headers={"x-forwarded-for": "198.51.100.7"}) for i in range(20)]
            admin = http.post("/api/admin/login", json=ADMIN, headers={"x-forwarded-for": "203.0.113.9"})
            *answers, mine = await asyncio.gather(*flood, admin)
        return [a.status_code for a in answers], mine.status_code

    flood, admin = asyncio.run(flood_and_admin())
    assert admin == 200, (admin, flood)
    assert flood.count(429) >= 15, flood  # two at a time from one address


def test_signing_out_is_never_held_back_by_sign_ins(tmp_path):
    client, panel = _app(tmp_path)
    _signed_in(client)
    panel.sign_ins_waiting = 12  # as during a flood of sign-ins
    panel.sign_ins_from["testclient"] = 2
    out = client.post("/api/admin/logout", json={})
    assert out.status_code == 200, out.text
    assert client.get("/api/admin/me").status_code == 401
