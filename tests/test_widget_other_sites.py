"""The widget on other websites (spec 024): a listed site may start its shop's talk-to-order calls and read the
answer; every other cross-site request is refused as before; the widget's files are public; one address may start
only so many calls in 10 minutes."""

import json
import shutil
from datetime import datetime
from pathlib import Path

import pytest

from livekit_web_fakes import TEST_KEY, TEST_SECRET, TEST_URL, FakeClock, FakeLiveKitApi, asgi
from order_agent.config import Settings
from order_agent.heads.livekit.web import (TOO_MANY_TEXT, CallStarts, JoinApi, LiveKitCalls, LiveKitPageFile,
                                           PhoneCallApi, ShopFile)
from order_agent.heads.shared.call_slot import CallSlot
from order_agent.jobs.registry import FRONT_DESK, HELP_LINE, TALK_TO_ORDER, JobRegistry

ROOT = Path(__file__).resolve().parent.parent
LISTED = "https://pizza.example.com"
OTHER = "https://other.example.com"


def _noon() -> datetime:
    return datetime(2026, 12, 9, 12, 0)


def shops(tmp_path: Path) -> Path:
    """A shops folder with two shops: my_pizza lists LISTED, your_pizza lists nothing."""
    root = tmp_path / "shops"
    for shop_id, sites in (("my_pizza", [LISTED, "http://localhost:8000"]), ("your_pizza", [])):
        folder = root / shop_id
        shutil.copytree(ROOT / "verticals" / "pizza", folder)
        for name in ("vertical.yaml", "menu.yaml"):
            path = folder / name
            path.write_text(path.read_text(encoding="utf-8").replace("demo_pizza", shop_id), encoding="utf-8")
        (folder / "sites.yaml").write_text(json.dumps({"allowed_sites": sites}), encoding="utf-8")
    return root


class Rig:
    def __init__(self, tmp_path: Path, limit: int = 5) -> None:
        self.settings = Settings(livekit_url=TEST_URL, livekit_api_key=TEST_KEY, livekit_api_secret=TEST_SECRET,
                                 internal_token="unit-test-internal", call_starts_per_10_min=limit)
        self.lk = FakeLiveKitApi()
        self.slot = CallSlot()
        self.seconds = 0.0
        registry = JobRegistry(ROOT / "restaurants", ROOT / "verticals", shops_dir=shops(tmp_path))
        self.calls = LiveKitCalls(lambda: self.settings, registry, slot=self.slot, api_factory=self.lk.factory,
                                  clock=_noon, sleep=FakeClock().sleep)
        self.api = JoinApi(self.calls, starts=CallStarts(lambda: self.settings, clock=lambda: self.seconds))

    async def join(self, body=None, origin=None, forwarded=None, method="POST", app=None):
        headers = {"content-type": "application/json", "host": "our.server.pk"}
        if origin is not None:
            headers["origin"] = origin
        if forwarded is not None:
            headers["x-forwarded-for"] = forwarded
        body = {"job_id": TALK_TO_ORDER, "choice_id": "my_pizza"} if body is None else body
        response = await asgi(app or self.api, method, "/api/livekit/join", json.dumps(body).encode(), headers)
        self.slot.release()  # the next start finds the line free
        return response


# --- User Story 1: a listed site starts its shop's calls


async def test_a_listed_site_starts_a_call_for_its_shop_and_may_read_the_pass(tmp_path):
    response = await Rig(tmp_path).join(origin=LISTED)
    assert response.status == 200 and response.json()["token"]
    assert response.headers["access-control-allow-origin"] == LISTED
    assert response.headers["vary"] == "Origin"
    assert "access-control-allow-credentials" not in response.headers


async def test_the_listed_origin_is_compared_exactly_as_a_browser_sends_it(tmp_path):
    """The review of 2027-01-02: the list is kept as browsers write Origin; anything else is not that site."""
    rig = Rig(tmp_path)
    assert (await rig.join(origin="http://localhost:8000")).status == 200
    for near in ("https://PIZZA.example.com", "https://pizza.example.com/", "https://pizza.example.com?",
                 " https://pizza.example.com", "https://pizza.example.com:"):
        assert (await rig.join(origin=near)).status == 403, near


async def test_the_preflight_says_yes_for_a_listed_site(tmp_path):
    rig = Rig(tmp_path)
    response = await rig.join(origin=LISTED, method="OPTIONS", body={})
    assert response.status == 204
    assert response.headers["access-control-allow-origin"] == LISTED
    assert response.headers["access-control-allow-methods"] == "POST"
    assert response.headers["access-control-allow-headers"] == "content-type"
    assert response.headers["access-control-max-age"] == "600" and response.headers["vary"] == "Origin"
    assert rig.lk.calls("create_dispatch") == []  # a preflight starts nothing


async def test_a_busy_line_is_said_in_a_way_the_listed_site_can_read(tmp_path):
    rig = Rig(tmp_path)
    rig.slot.try_acquire()
    response = await asgi(rig.api, "POST", "/api/livekit/join", json.dumps({"job_id": TALK_TO_ORDER,
                          "choice_id": "my_pizza"}).encode(), {"content-type": "application/json", "origin": LISTED,
                          "host": "our.server.pk"})
    assert response.status == 409 and response.headers["access-control-allow-origin"] == LISTED


async def test_the_widget_and_the_call_library_are_public_files():
    for app, path, params in ((ShopFile(), "/shop-files/widget.js", {"name": "widget.js"}),
                              (LiveKitPageFile(), "/livekit/vendor/livekit-client.esm.mjs",
                               {"name": "vendor/livekit-client.esm.mjs"})):
        response = await asgi(app, "GET", path, path_params=params)
        assert response.status == 200 and response.headers["access-control-allow-origin"] == "*", path
    page = await asgi(LiveKitPageFile(), "GET", "/livekit/app.js", path_params={"name": "app.js"})
    assert "access-control-allow-origin" not in page.headers  # only the files a widget loads


# --- User Story 2: other websites are refused


@pytest.mark.parametrize("origin, body", [
    (OTHER, None),  # not on any list
    (LISTED, {"job_id": TALK_TO_ORDER, "choice_id": "your_pizza"}),  # another shop's
    (LISTED, {"job_id": TALK_TO_ORDER, "choice_id": "demo_pizza"}),  # a sample with no list
    (LISTED, {"job_id": HELP_LINE, "choice_id": "bundu_khan"}),  # another job
    (LISTED, {"job_id": TALK_TO_ORDER, "choice_id": "nowhere"}),
    ("https://pizza.example.com.evil.com", None), ("http://pizza.example.com", None), ("null", None),
])
async def test_any_other_cross_site_start_is_refused_and_unreadable(tmp_path, origin, body):
    rig = Rig(tmp_path)
    response = await rig.join(body, origin=origin)
    assert response.status == 403 and "access-control-allow-origin" not in response.headers
    assert rig.lk.calls("create_dispatch") == []


async def test_a_body_that_is_not_json_from_another_site_is_refused(tmp_path):
    rig = Rig(tmp_path)
    response = await asgi(rig.api, "POST", "/api/livekit/join", b"{not json", {"content-type": "application/json",
                          "origin": LISTED, "host": "our.server.pk"})
    assert response.status == 403


async def test_the_preflight_is_refused_for_a_site_on_no_list(tmp_path):
    response = await Rig(tmp_path).join(origin=OTHER, method="OPTIONS", body={})
    assert response.status == 403 and "access-control-allow-origin" not in response.headers


async def test_a_deeply_nested_body_is_refused_not_a_crash(tmp_path, monkeypatch):
    """How deep the JSON reader may go depends on the platform (Linux reads 5000 levels where Windows stops), so the
    reader is made to give up here as it does on a body too deep for it."""
    import order_agent.heads.livekit.web as web

    def too_deep(*_args, **_kwargs):
        raise RecursionError("maximum recursion depth exceeded while decoding a JSON array")

    monkeypatch.setattr(web.json, "loads", too_deep)
    rig = Rig(tmp_path)
    body = b'{"job_id": "talk_to_order", "choice_id": "my_pizza", "x": [[[]]]}'
    for origin in (LISTED, OTHER):
        response = await asgi(rig.api, "POST", "/api/livekit/join", body, {"content-type": "application/json",
                              "origin": origin, "host": "our.server.pk"})
        assert response.status == 403, origin
    own = await asgi(rig.api, "POST", "/api/livekit/join", body, {"content-type": "application/json"})
    assert own.status == 400


async def test_phone_calls_are_not_limited(tmp_path):
    """The review of 2027-01-02: the limit is for the public start; phone calls are our own tool, behind the login
    (phone_tests.py starts a dozen in a row)."""
    assert PhoneCallApi(Rig(tmp_path).calls).starts is None


async def test_ipv6_callers_are_counted_by_their_network(tmp_path):
    rig = Rig(tmp_path, limit=1)
    assert (await rig.join(origin=LISTED, forwarded="2001:db8:1:2::10")).status == 200
    assert (await rig.join(origin=LISTED, forwarded="2001:db8:1:2::99")).status == 429  # the same /64
    assert (await rig.join(origin=LISTED, forwarded="2001:db8:1:3::10")).status == 200


async def test_the_last_forwarded_header_is_the_one_our_proxy_added(tmp_path):
    rig = Rig(tmp_path, limit=1)
    scope_headers = {"content-type": "application/json", "origin": LISTED, "host": "our.server.pk"}
    body = json.dumps({"job_id": TALK_TO_ORDER, "choice_id": "my_pizza"}).encode()
    from livekit_web_fakes import Response  # noqa: F401 (the helper below builds its own scope)

    async def start(forged: str, real: str):
        sent = []
        headers = [(k.encode(), v.encode()) for k, v in scope_headers.items()]
        headers += [(b"x-forwarded-for", forged.encode()), (b"x-forwarded-for", real.encode())]
        scope = {"type": "http", "method": "POST", "path": "/api/livekit/join", "headers": headers,
                 "client": ("127.0.0.1", 50000), "path_params": {}}
        messages = [{"type": "http.request", "body": body, "more_body": False}]

        async def receive():
            return messages.pop(0)

        async def send(message):
            sent.append(message)

        await rig.api(scope, receive, send)
        rig.slot.release()
        return next(m for m in sent if m["type"] == "http.response.start")["status"]

    assert await start("1.1.1.1", "203.0.113.5") == 200
    assert await start("9.9.9.9", "203.0.113.5") == 429  # a new forged first line does not make a new caller


async def test_a_phone_call_from_another_site_is_refused_even_for_a_listed_one(tmp_path):
    rig = Rig(tmp_path)
    app = PhoneCallApi(rig.calls)
    response = await rig.join({"job_id": "restaurant_order", "choice_id": "bundu_khan", "phone_id": "x"},
                              origin=LISTED, app=app)
    assert response.status == 403


async def test_our_own_pages_are_as_before(tmp_path):
    rig = Rig(tmp_path)
    own = await rig.join({"job_id": TALK_TO_ORDER, "choice_id": "demo_pizza"}, origin="https://our.server.pk")
    none = await rig.join({"job_id": TALK_TO_ORDER, "choice_id": "demo_pizza"})
    assert own.status == 200 and none.status == 200
    assert "access-control-allow-origin" not in own.headers and "access-control-allow-origin" not in none.headers


# --- User Story 4: limits on starting calls


async def test_the_sixth_start_in_ten_minutes_from_one_address_is_refused(tmp_path):
    rig = Rig(tmp_path)
    for _ in range(5):
        assert (await rig.join(origin=LISTED)).status == 200
    refused = await rig.join(origin=LISTED)
    assert refused.status == 429 and refused.json() == {"error": "too_many", "message": TOO_MANY_TEXT}
    assert TOO_MANY_TEXT == "Too many calls from here just now: please try again in a few minutes."
    assert refused.headers["access-control-allow-origin"] == LISTED  # the widget can show it
    rig.seconds = 601  # ten minutes on
    assert (await rig.join(origin=LISTED)).status == 200


async def test_the_limit_is_per_caller_behind_our_proxy(tmp_path):
    rig = Rig(tmp_path, limit=2)
    for _ in range(2):
        assert (await rig.join(origin=LISTED, forwarded="203.0.113.5")).status == 200
    assert (await rig.join(origin=LISTED, forwarded="203.0.113.5")).status == 429
    assert (await rig.join(origin=LISTED, forwarded="198.51.100.7")).status == 200  # another caller


async def test_refused_and_busy_starts_do_not_count(tmp_path):
    rig = Rig(tmp_path, limit=1)
    for _ in range(3):
        assert (await rig.join(origin=OTHER)).status == 403
        rig.slot.try_acquire()
        busy = await asgi(rig.api, "POST", "/api/livekit/join", json.dumps({"job_id": TALK_TO_ORDER,
                          "choice_id": "my_pizza"}).encode(), {"content-type": "application/json"})
        rig.slot.release()
        assert busy.status == 409
        assert (await rig.join({"job_id": TALK_TO_ORDER, "choice_id": "nowhere"})).status == 400
    assert (await rig.join(origin=LISTED)).status == 200
    assert (await rig.join(origin=LISTED)).status == 429


async def test_our_own_pages_are_limited_too(tmp_path):
    rig = Rig(tmp_path, limit=1)
    assert (await rig.join({"job_id": TALK_TO_ORDER, "choice_id": "demo_pizza"})).status == 200
    assert (await rig.join({"job_id": TALK_TO_ORDER, "choice_id": "demo_pizza"})).status == 429


def test_the_count_forgets_old_addresses():
    now = [0.0]
    starts = CallStarts(lambda: Settings(call_starts_per_10_min=1), clock=lambda: now[0])
    for n in range(1000):
        starts.started(f"10.0.{n // 250}.{n % 250}")
    now[0] = 700
    starts.started("10.9.9.9")
    assert starts.remembered() == 1  # the others' starts are older than ten minutes


def test_the_limit_comes_from_the_settings(monkeypatch):
    from order_agent.config import load_settings

    monkeypatch.setattr("order_agent.config.load_dotenv", lambda: None)
    assert load_settings().call_starts_per_10_min == 5
    monkeypatch.setenv("ORDER_AGENT_CALL_STARTS_PER_10_MIN", "12")
    assert load_settings().call_starts_per_10_min == 12


def test_ipv4_callers_seen_as_ipv6_are_counted_one_by_one():
    """The re-review of 2027-01-02: on a dual-stack server IPv4 callers arrive as ::ffff:a.b.c.d."""
    starts = CallStarts(lambda: Settings(call_starts_per_10_min=1), clock=lambda: 0.0)
    starts.started("::ffff:1.2.3.4")
    assert not starts.allowed("::ffff:1.2.3.4") and not starts.allowed("1.2.3.4")
    assert starts.allowed("::ffff:5.6.7.8") and starts.allowed("::1")


# --- spec 026: a clinic's website starts its front desk's calls

CLINIC = "https://clinic.example.com"


def with_desks(rig: "Rig", tmp_path: Path) -> "Rig":
    """Two front desks beside the shops: pearl_dental lists CLINIC, zest_dental lists nothing."""
    for business_id, sites in (("pearl_dental", [CLINIC]), ("zest_dental", [])):
        folder = tmp_path / "shops" / business_id
        shutil.copytree(ROOT / "tests" / "fixtures" / "verticals" / "dentist", folder)
        for name in ("vertical.yaml", "practice.yaml"):
            path = folder / name
            path.write_text(path.read_text(encoding="utf-8").replace("test_dentist", business_id), encoding="utf-8")
        (folder / "sites.yaml").write_text(json.dumps({"allowed_sites": sites}), encoding="utf-8")
    return rig


def desk(business_id: str = "pearl_dental") -> dict:
    return {"job_id": FRONT_DESK, "choice_id": business_id}


async def test_a_listed_clinic_site_starts_its_front_desk_and_may_read_the_pass(tmp_path):
    rig = with_desks(Rig(tmp_path), tmp_path)
    response = await rig.join(desk(), origin=CLINIC)
    assert response.status == 200 and response.json()["token"]
    assert response.headers["access-control-allow-origin"] == CLINIC and response.headers["vary"] == "Origin"


@pytest.mark.parametrize("body, origin", [
    (desk(), OTHER),                                       # on no list
    (desk("zest_dental"), CLINIC),                         # another clinic
    ({"job_id": TALK_TO_ORDER, "choice_id": "my_pizza"}, CLINIC),  # a clinic's site starting a shop's call
    (desk(), LISTED),                                      # a shop's site starting a clinic's call
    ({"job_id": HELP_LINE, "choice_id": "pearl_dental"}, CLINIC),  # another job
    ({"job_id": FRONT_DESK, "choice_id": "nowhere"}, CLINIC),
], ids=["unlisted", "another clinic", "shop from clinic site", "clinic from shop site", "help line", "unknown"])
async def test_every_other_cross_site_front_desk_start_is_refused(tmp_path, body, origin):
    rig = with_desks(Rig(tmp_path), tmp_path)
    response = await rig.join(body, origin=origin)
    assert response.status == 403 and "access-control-allow-origin" not in response.headers
    assert rig.lk.calls("create_dispatch") == []  # no call was started


async def test_the_preflight_says_yes_to_a_clinics_site(tmp_path):
    rig = with_desks(Rig(tmp_path), tmp_path)
    assert (await rig.join(origin=CLINIC, method="OPTIONS")).status == 204
    assert (await rig.join(origin=OTHER, method="OPTIONS")).status == 403


async def test_front_desk_and_shop_starts_share_one_count(tmp_path):
    rig = with_desks(Rig(tmp_path, limit=2), tmp_path)
    assert (await rig.join(desk(), origin=CLINIC)).status == 200
    assert (await rig.join(origin=LISTED)).status == 200
    assert (await rig.join(desk(), origin=CLINIC)).status == 429
