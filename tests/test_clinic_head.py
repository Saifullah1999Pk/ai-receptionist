"""The front desk's real connectors in the LiveKit head (spec 023 FR-022, contracts/connectors.md, research R7):
Google Calendar and the WhatsApp Cloud API, against a fake server on localhost (no internet), and which connectors a
call gets from the settings (contracts/settings.md)."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from order_agent.config import Settings, load_settings
from order_agent.heads.livekit.desk import FileCalendar, GoogleCalendar, WhatsAppMessenger, desk_view
from order_agent.jobs.capabilities.connectors import Answer, Appointment
from order_agent.model.slots import Busy

KARACHI = ZoneInfo("Asia/Karachi")
ELEVEN = datetime(2027, 1, 5, 11, tzinfo=KARACHI)


class Token:
    token, valid = "test-token", True

    def refresh(self, request):  # pragma: no cover - valid
        raise AssertionError("not needed")


def booking(id=""):
    return Appointment(id=id, business_id="demo_clinic", provider_id="ayesha-khan", service_id="consultation",
                       start=ELEVEN, end=ELEVEN + timedelta(minutes=20), patient_name="Ali Raza", phone="+923001234567")


def event(id, start, end, private=None, status="confirmed", transparency=None):
    found = {"id": id, "status": status, "start": {"dateTime": start}, "end": {"dateTime": end}, "summary": "x"}
    if private is not None:
        found["extendedProperties"] = {"private": private}
    if transparency:
        found["transparency"] = transparency
    return found


OURS = {"agent": "ai-receptionist", "business": "demo_clinic", "provider": "ayesha-khan", "service": "consultation",
        "phone": "+923001234567", "patient": "Ali Raza", "status": "booked"}


@pytest.fixture
async def google():
    """A fake Google Calendar API: records what it is asked, answers from ``state``."""
    state = {"requests": [], "events": [], "status": 200}

    async def events(request):
        state["requests"].append((request.method, request.path, dict(request.query), request.headers.get("Authorization"),
                                  await request.json() if request.can_read_body else None))
        if state["status"] != 200:
            return web.json_response({"error": {"message": "Rate Limit Exceeded"}}, status=state["status"])
        if request.method == "GET":
            pages = state.get("pages")
            if pages:  # one page per request, with the token of the next
                token = request.query.get("pageToken", "0")
                page = {"items": pages[int(token)]}
                if int(token) + 1 < len(pages):
                    page["nextPageToken"] = str(int(token) + 1)
                return web.json_response(page)
            return web.json_response({"items": state["events"]})
        if request.method == "POST":
            return web.json_response({"id": "evt-new", **(await request.json())})
        return web.json_response({"id": request.match_info["event"]})

    app = web.Application()
    app.router.add_route("*", "/calendars/{calendar}/events", events)
    app.router.add_route("*", "/calendars/{calendar}/events/{event}", events)
    server = TestServer(app)
    await server.start_server()
    state["url"] = str(server.make_url("")).rstrip("/")
    yield state
    await server.close()


def calendar(google) -> GoogleCalendar:
    return GoogleCalendar(Token(), "clinic@group.calendar.google.com", base_url=google["url"])


async def test_busy_reads_our_bookings_and_the_clinics_own_blocks(google):
    google["events"] = [
        event("e1", "2027-01-05T11:00:00+05:00", "2027-01-05T11:20:00+05:00", OURS),
        event("e2", "2027-01-05T06:00:00Z", "2027-01-05T07:00:00Z"),  # added by hand: 11:00-12:00 in Karachi
        # marked "Free" (all-day events are, by default): still the business's own block (the review of 2027-01-02)
        event("e3", "2027-01-05T13:00:00+05:00", "2027-01-05T14:00:00+05:00", transparency="transparent"),
        {"id": "e4", "status": "confirmed", "start": {"date": "2027-01-06"}, "end": {"date": "2027-01-07"},
         "transparency": "transparent"},  # all day: "Clinic closed"
    ]
    busy = await calendar(google).busy(ELEVEN.replace(hour=0), ELEVEN.replace(hour=0) + timedelta(days=2))
    assert busy == [Busy(ELEVEN, ELEVEN + timedelta(minutes=20), "ayesha-khan"), Busy(ELEVEN, ELEVEN + timedelta(hours=1), ""),
                    Busy(ELEVEN.replace(hour=13), ELEVEN.replace(hour=14), ""),
                    Busy(datetime(2027, 1, 6, tzinfo=KARACHI), datetime(2027, 1, 7, tzinfo=KARACHI), "")]
    method, path, query, auth, _ = google["requests"][0]
    assert (method, path, auth) == ("GET", "/calendars/clinic@group.calendar.google.com/events", "Bearer test-token")
    assert query["singleEvents"] == "true" and query["timeMin"] == "2027-01-05T00:00:00+05:00"


async def test_find_asks_for_our_events_for_that_number(google):
    google["events"] = [event("e1", "2027-01-05T11:00:00+05:00", "2027-01-05T11:20:00+05:00", OURS)]
    [found] = await calendar(google).find("+923001234567", ELEVEN.replace(hour=0), ELEVEN.replace(hour=23))
    assert found == booking("e1")
    query = google["requests"][0][2]
    assert query["privateExtendedProperty"] == "phone=+923001234567"


async def test_create_writes_the_event_layout(google):
    answer, event_id = await calendar(google).create(booking())
    assert answer == Answer.done() and event_id == "evt-new"
    method, _, _, _, body = google["requests"][0]
    assert method == "POST"
    assert body["summary"] == "ayesha-khan: consultation: Ali Raza"
    assert body["start"] == {"dateTime": "2027-01-05T11:00:00+05:00"} and "+923001234567" in body["description"]
    assert body["extendedProperties"]["private"] == OURS


async def test_update_patches_the_time_and_a_cancellation_cancels_the_event(google):
    moved = booking("e1").moved_to(ELEVEN + timedelta(hours=1))
    assert await calendar(google).update(moved) == Answer.done()
    assert await calendar(google).update(booking("e1").with_status("cancelled")) == Answer.done()
    (m1, p1, _, _, b1), (_, _, _, _, b2) = google["requests"]
    assert (m1, p1) == ("PATCH", "/calendars/clinic@group.calendar.google.com/events/e1")
    assert b1["start"] == {"dateTime": "2027-01-05T12:00:00+05:00"} and b1["extendedProperties"]["private"]["status"] == "booked"
    assert b2["status"] == "cancelled" and b2["extendedProperties"]["private"]["status"] == "cancelled"


async def test_google_saying_no_is_failed_and_a_server_error_while_saving_is_unknown(google):
    google["status"] = 403
    assert (await calendar(google).create(booking()))[0].status == "failed"
    google["status"] = 503
    assert (await calendar(google).create(booking()))[0].status == "unknown"
    assert isinstance(await calendar(google).busy(ELEVEN, ELEVEN + timedelta(hours=1)), Answer)


async def test_an_unreachable_google_is_unknown():
    gone = GoogleCalendar(Token(), "c", base_url="http://127.0.0.1:9")  # nothing listens there
    assert (await gone.create(booking()))[0].status == "unknown"


# --- WhatsApp


@pytest.fixture
async def meta():
    state = {"requests": [], "answer": ({"messages": [{"id": "wamid.1"}]}, 200)}

    async def messages(request):
        state["requests"].append((request.path, request.headers.get("Authorization"), await request.json()))
        body, status = state["answer"]
        return web.json_response(body, status=status)

    app = web.Application()
    app.router.add_post("/{phone_id}/messages", messages)
    server = TestServer(app)
    await server.start_server()
    state["url"] = str(server.make_url("")).rstrip("/")
    yield state
    await server.close()


async def test_a_whatsapp_message_is_sent_as_text(meta):
    messenger = WhatsAppMessenger("wa-token", "1234567890", base_url=meta["url"])
    assert await messenger.send("+923001234567", "Booked.") == Answer.done()
    [(path, auth, body)] = meta["requests"]
    assert (path, auth) == ("/1234567890/messages", "Bearer wa-token")
    assert body == {"messaging_product": "whatsapp", "to": "923001234567", "type": "text", "text": {"body": "Booked."}}


async def test_a_refused_message_is_failed_with_metas_reason(meta):
    meta["answer"] = ({"error": {"message": "(#131047) Re-engagement message", "code": 131047}}, 400)
    answer = await WhatsAppMessenger("t", "1", base_url=meta["url"]).send("+923001234567", "Hi")
    assert answer.status == "failed" and "Re-engagement" in answer.reason


# --- which connectors a call gets


def test_settings_read_the_front_desk_keys(monkeypatch):
    monkeypatch.setattr("order_agent.config.load_dotenv", lambda: None)
    monkeypatch.setenv("ORDER_AGENT_CALENDARS", "demo_clinic=abc@group.calendar.google.com, test_dentist = xyz")
    monkeypatch.setenv("ORDER_AGENT_GOOGLE_KEY_FILE", "keys/service-account.json")
    monkeypatch.setenv("ORDER_AGENT_WHATSAPP_TOKEN", "secret")
    monkeypatch.setenv("ORDER_AGENT_WHATSAPP_PHONE_ID", "123")
    monkeypatch.setenv("ORDER_AGENT_STAFF_WHATSAPP", "0333 0000000")
    settings = load_settings()
    assert settings.calendars == {"demo_clinic": "abc@group.calendar.google.com", "test_dentist": "xyz"}
    assert str(settings.google_key_file).replace("\\", "/") == "keys/service-account.json"
    assert settings.whatsapp_phone_id == "123" and settings.staff_whatsapp == "+923330000000"
    assert "secret" not in repr(settings)


def test_no_settings_give_the_calendar_kept_in_a_file(tmp_path):
    view = desk_view(Settings(reports_dir=tmp_path), "front_desk", "demo_clinic")
    assert set(view) == {"calendar"} and isinstance(view["calendar"], FileCalendar)
    assert view["calendar"].path == tmp_path / "front-desk" / "demo_clinic.json"
    assert desk_view(Settings(), "talk_to_order", "demo_pizza") is None


def test_whatsapp_gives_the_messenger_and_the_staff_number(tmp_path):
    view = desk_view(Settings(reports_dir=tmp_path, whatsapp_token="t", whatsapp_phone_id="1",
                              staff_whatsapp="+923330000000"), "front_desk", "demo_clinic")
    assert set(view) == {"calendar", "messenger", "staff_number"} and isinstance(view["messenger"], WhatsAppMessenger)


def test_a_calendar_is_given_only_to_its_business(tmp_path, monkeypatch):
    key = tmp_path / "key.json"
    key.write_text("{}", encoding="utf-8")
    monkeypatch.setattr("order_agent.heads.livekit.desk._credentials", lambda path: Token())
    settings = Settings(google_key_file=key, calendars={"demo_clinic": "abc"})
    view = desk_view(settings, "front_desk", "demo_clinic")
    assert isinstance(view["calendar"], GoogleCalendar) and view["calendar"].calendar_id == "abc"
    assert desk_view(settings, "front_desk", "demo_clinic")["calendar"] is view["calendar"]  # one per business
    assert isinstance(desk_view(settings.model_copy(update={"reports_dir": tmp_path}), "front_desk", "test_dentist")[
        "calendar"], FileCalendar)


def test_a_missing_key_file_is_logged_and_the_file_calendar_used(tmp_path):
    settings = Settings(reports_dir=tmp_path, google_key_file=tmp_path / "missing.json", calendars={"demo_clinic": "abc"})
    assert isinstance(desk_view(settings, "front_desk", "demo_clinic")["calendar"], FileCalendar)


def test_the_start_says_what_the_front_desk_is_connected_to():
    from order_agent.heads.livekit.desk import setup_note

    assert setup_note(Settings()) == ("Front desk: calendars kept in reports/front-desk/ (ORDER_AGENT_CALENDARS not set); "
                                      "WhatsApp not set up: messages are reported as not sent")
    note = setup_note(Settings(google_key_file="k.json", calendars={"demo_clinic": "abc"}, whatsapp_token="t",
                               whatsapp_phone_id="1", staff_whatsapp="+923330000000"))
    assert note == "Front desk: Google Calendar for demo_clinic; WhatsApp set up, staff number ****0000"
    assert "secret" not in setup_note(Settings(whatsapp_token="secret", whatsapp_phone_id="1"))


# --- the review of 2027-01-02


async def test_busy_reads_every_page(google):
    google["pages"] = [[event("e1", "2027-01-05T10:00:00+05:00", "2027-01-05T10:20:00+05:00", OURS)],
                       [event("e2", "2027-01-05T12:00:00+05:00", "2027-01-05T12:30:00+05:00")]]
    busy = await calendar(google).busy(ELEVEN.replace(hour=0), ELEVEN.replace(hour=23))
    assert [b.start.hour for b in busy] == [10, 12] and google["requests"][1][2]["pageToken"] == "1"


async def test_an_event_whose_time_cannot_be_read_makes_the_calendar_unusable_not_free(google):
    google["events"] = [{"id": "e1", "status": "confirmed", "start": {"dateTime": "tuesday"}, "end": {}}]
    answer = await calendar(google).busy(ELEVEN.replace(hour=0), ELEVEN.replace(hour=23))
    assert isinstance(answer, Answer) and answer.status == "failed" and "could not be read" in answer.reason


async def test_a_time_without_an_offset_is_in_the_events_own_zone(google):
    google["events"] = [{"id": "e1", "status": "confirmed", "start": {"dateTime": "2027-01-05T11:00:00",
                                                                       "timeZone": "Asia/Karachi"},
                         "end": {"dateTime": "2027-01-05T12:00:00", "timeZone": "Asia/Karachi"}}]
    [busy] = await calendar(google).busy(ELEVEN.replace(hour=0), ELEVEN.replace(hour=23))
    assert busy.start == ELEVEN


async def test_find_keeps_only_bookings_that_start_in_the_day(google):
    google["events"] = [event("e1", "2027-01-04T23:50:00+05:00", "2027-01-05T00:10:00+05:00", OURS),
                        event("e2", "2027-01-05T11:00:00+05:00", "2027-01-05T11:20:00+05:00", OURS)]
    found = await calendar(google).find("+923001234567", ELEVEN.replace(hour=0), ELEVEN.replace(hour=23, minute=59))
    assert [a.id for a in found] == ["e2"]


async def test_a_calendar_in_a_file_is_shared_by_every_calls_process(tmp_path):
    path = tmp_path / "front-desk" / "demo_clinic.json"
    first, second = FileCalendar(path), FileCalendar(path)  # two calls, as on Linux: two processes
    answer, event_id = await first.create(booking())
    assert answer == Answer.done()
    [found] = await second.find("+923001234567", ELEVEN.replace(hour=0), ELEVEN.replace(hour=23))
    assert found.id == event_id and found.start == ELEVEN
    assert await second.update(found.with_status("cancelled")) == Answer.done()
    assert await first.busy(ELEVEN.replace(hour=0), ELEVEN.replace(hour=23)) == []
    assert FileCalendar(path).events[event_id].status == "cancelled"  # after a restart too
    _, other_id = await FileCalendar(path).create(booking())
    assert other_id != event_id


async def test_a_broken_calendar_file_answers_failed_instead_of_stopping_every_call(tmp_path):
    path = tmp_path / "front-desk" / "demo_clinic.json"
    path.parent.mkdir(parents=True)
    path.write_text("{not json", encoding="utf-8")
    broken = FileCalendar(path)  # no exception: the call starts
    answer = await broken.busy(ELEVEN, ELEVEN + timedelta(hours=1))
    assert isinstance(answer, Answer) and answer.status == "failed" and "cannot be read" in answer.reason
    assert (await broken.create(booking()))[0].status == "failed"
    assert path.read_text(encoding="utf-8") == "{not json"  # left for someone to look at
