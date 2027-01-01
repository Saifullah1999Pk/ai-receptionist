"""The front desk's real connectors (spec 023, contracts/connectors.md): Google Calendar and the WhatsApp Cloud API,
and which of them a call gets from the settings (contracts/settings.md).

Both answer as the connector interface says and never raise: Google or Meta saying no is ``failed`` with their
reason; no answer, a broken connection, or a server error while saving (it may or may not have been saved) is
``unknown``. The event layout is research R7: the agent's events carry private extended properties (``agent``,
``business``, ``provider``, ``service``, ``phone``, ``patient``, ``status``); any other event in the calendar is the
business's own block, busy for every provider, even when it is marked "Free" (Google's default for all-day events: a
"Clinic closed" day must block; the review of 2027-01-02). An event whose time cannot be read makes the answer
``failed``, never free time. A cancellation cancels the event.

``desk_view`` gives a front-desk call the connectors its settings allow: a business's calendar if its id is in
``ORDER_AGENT_CALENDARS`` and the key file is there, else a ``FileCalendar`` in the reports folder (LiveKit runs each
call in its own process on Linux, so a calendar kept in memory would start empty every call: the review of
2027-01-02); WhatsApp if the token and phone id are set. The job registry fills in the rest ("not set up").
"""

from __future__ import annotations

import asyncio
import json
import os
import uuid
from dataclasses import asdict
from datetime import date, datetime, time
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import aiohttp
from loguru import logger

from order_agent.config import Settings
from order_agent.jobs.capabilities.connectors import Answer, Appointment, MemoryCalendar
from order_agent.jobs.registry import FRONT_DESK
from order_agent.model.phone_numbers import masked
from order_agent.model.slots import Busy

CALENDAR_API = "https://www.googleapis.com/calendar/v3"
GRAPH_API = "https://graph.facebook.com/v21.0"
SCOPE = "https://www.googleapis.com/auth/calendar.events"
AGENT = "ai-receptionist"
HTTP_SECS = 15  # the capability's own wait (answer_seconds) is shorter, and decides
MAX_PAGES = 10  # of 250 events each: a day's events at most


def _credentials(path: Path) -> Any:
    from google.oauth2 import service_account

    return service_account.Credentials.from_service_account_file(str(path), scopes=[SCOPE])


def _reason(data: Any, status: int) -> str:
    error = data.get("error") if isinstance(data, dict) else None
    message = error.get("message") if isinstance(error, dict) else None
    return f"{status}: {message}" if message else f"it answered {status}"


class GoogleCalendar:
    def __init__(self, credentials: Any, calendar_id: str, *, base_url: str = CALENDAR_API) -> None:
        self.credentials = credentials
        self.calendar_id = calendar_id
        self.base_url = base_url.rstrip("/")
        self._refreshing = asyncio.Lock()

    async def _token(self) -> str:
        async with self._refreshing:
            if not self.credentials.valid:
                from google.auth.transport.requests import Request

                await asyncio.to_thread(self.credentials.refresh, Request())
        return self.credentials.token

    async def _call(self, method: str, path: str, *, params: Any = None, body: dict | None = None) -> tuple[int, Any]:
        """(status, JSON) from Google; raises on a broken connection (the callers turn it into an answer)."""
        headers = {"Authorization": f"Bearer {await self._token()}"}
        url = f"{self.base_url}/calendars/{self.calendar_id}/events{path}"
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=HTTP_SECS)) as session:
            async with session.request(method, url, params=params, json=body, headers=headers) as response:
                try:
                    data = await response.json(content_type=None)
                except ValueError:
                    data = None
                return response.status, data

    async def _events(self, start: datetime, end: datetime, extra: list[tuple[str, str]]) -> list[dict] | Answer:
        params = [("timeMin", start.isoformat()), ("timeMax", end.isoformat()), ("singleEvents", "true"),
                  ("orderBy", "startTime"), ("maxResults", "250"), *extra]
        events: list[dict] = []
        token = None
        for _ in range(MAX_PAGES):
            try:
                status, data = await self._call("GET", "", params=params + ([("pageToken", token)] if token else []))
            except Exception as exc:  # broken connection, timeout, a token that cannot be refreshed
                return Answer.unknown(f"Google Calendar could not be reached ({type(exc).__name__})")
            if status != 200 or not isinstance(data, dict):
                return Answer.failed(f"Google Calendar answered {_reason(data, status)}")
            events += [e for e in data.get("items", []) if isinstance(e, dict) and e.get("status") != "cancelled"]
            token = data.get("nextPageToken")
            if not token:
                return events
        return Answer.failed(f"Google Calendar has more than {MAX_PAGES * 250} events that day")

    async def busy(self, start: datetime, end: datetime) -> list[Busy] | Answer:
        events = await self._events(start, end, [])
        if isinstance(events, Answer):
            return events
        found = []
        for event in events:
            span = _span(event, start.tzinfo)
            if span is None:  # never taken as free time
                return Answer.failed(f"an event in Google Calendar could not be read ({event.get('id')!r})")
            private = _private(event)
            if private.get("agent") == AGENT and event.get("transparency") == "transparent":
                continue  # one of ours marked free by hand
            ours = private.get("agent") == AGENT
            if ours and private.get("status") == "cancelled":
                continue
            found.append(Busy(span[0], span[1], private.get("provider", "") if ours else ""))
        return found

    async def find(self, phone: str, start: datetime, end: datetime) -> list[Appointment] | Answer:
        events = await self._events(start, end, [("privateExtendedProperty", f"phone={phone}")])
        if isinstance(events, Answer):
            return events
        found = []
        for event in events:
            appointment = _appointment(event, start.tzinfo)
            if (appointment is not None and appointment.phone == phone and appointment.status != "cancelled"
                    and start <= appointment.start < end):
                found.append(appointment)
        return found

    async def create(self, appointment: Appointment) -> tuple[Answer, str]:
        answer, data = await self._save("POST", "", _event_body(appointment))
        event_id = data.get("id") if isinstance(data, dict) else None
        if answer.status == "done" and not isinstance(event_id, str):
            return Answer.unknown("Google Calendar did not give the event's id"), ""
        return answer, event_id or ""

    async def update(self, appointment: Appointment) -> Answer:
        body = _event_body(appointment)
        if appointment.status == "cancelled":
            body["status"] = "cancelled"
        answer, _ = await self._save("PATCH", f"/{appointment.id}", body)
        return answer

    async def _save(self, method: str, path: str, body: dict) -> tuple[Answer, Any]:
        try:
            status, data = await self._call(method, path, body=body)
        except Exception as exc:
            return Answer.unknown(f"Google Calendar could not be reached ({type(exc).__name__})"), None
        if 200 <= status < 300:
            return Answer.done(), data
        if status >= 500:  # it may or may not have been saved
            return Answer.unknown(f"Google Calendar answered {_reason(data, status)}"), data
        return Answer.failed(f"Google Calendar answered {_reason(data, status)}"), data


def _private(event: dict) -> dict:
    properties = event.get("extendedProperties")
    private = properties.get("private") if isinstance(properties, dict) else None
    return private if isinstance(private, dict) else {}


def _moment(value: Any, zone: Any) -> datetime | None:
    if not isinstance(value, dict):
        return None
    try:
        if "dateTime" in value:
            moment = datetime.fromisoformat(value["dateTime"])
            if moment.tzinfo is None:  # no offset: in the event's own zone (else the day's)
                moment = moment.replace(tzinfo=ZoneInfo(value["timeZone"]) if value.get("timeZone") else zone)
            return moment.astimezone(zone)
        if "date" in value:  # an all-day event, in the calendar's day
            return datetime.combine(date.fromisoformat(value["date"]), time(0), zone or ZoneInfo("UTC"))
    except (TypeError, ValueError, KeyError):
        return None
    return None


def _span(event: dict, zone: Any) -> tuple[datetime, datetime] | None:
    start, end = _moment(event.get("start"), zone), _moment(event.get("end"), zone)
    return (start, end) if start is not None and end is not None and start < end else None


def _appointment(event: dict, zone: Any) -> Appointment | None:
    private, span = _private(event), _span(event, zone)
    if private.get("agent") != AGENT or span is None or not isinstance(event.get("id"), str):
        return None
    status = private.get("status") if private.get("status") in ("booked", "confirmed", "cancelled") else "booked"
    return Appointment(id=event["id"], business_id=private.get("business", ""), provider_id=private.get("provider", ""),
                       service_id=private.get("service", ""), start=span[0], end=span[1],
                       patient_name=private.get("patient", ""), phone=private.get("phone", ""), status=status)


def _event_body(appointment: Appointment) -> dict:
    return {
        "summary": f"{appointment.provider_id}: {appointment.service_id}: {appointment.patient_name}",
        "description": f"Booked by the automated assistant. Caller: {appointment.patient_name}, {appointment.phone}.",
        "start": {"dateTime": appointment.start.isoformat()},
        "end": {"dateTime": appointment.end.isoformat()},
        "extendedProperties": {"private": {
            "agent": AGENT, "business": appointment.business_id, "provider": appointment.provider_id,
            "service": appointment.service_id, "phone": appointment.phone, "patient": appointment.patient_name,
            "status": appointment.status}},
    }


class WhatsAppMessenger:
    def __init__(self, token: str, phone_number_id: str, *, base_url: str = GRAPH_API) -> None:
        self._token = token
        self.phone_number_id = phone_number_id
        self.base_url = base_url.rstrip("/")

    def __repr__(self) -> str:  # never the token
        return f"WhatsAppMessenger(phone_number_id={self.phone_number_id!r})"

    async def send(self, to: str, text: str) -> Answer:
        body = {"messaging_product": "whatsapp", "to": to.lstrip("+"), "type": "text", "text": {"body": text}}
        headers = {"Authorization": f"Bearer {self._token}"}
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=HTTP_SECS)) as session:
                async with session.post(f"{self.base_url}/{self.phone_number_id}/messages", json=body,
                                        headers=headers) as response:
                    try:
                        data = await response.json(content_type=None)
                    except ValueError:
                        data = None
                    status = response.status
        except Exception as exc:
            return Answer.unknown(f"WhatsApp could not be reached ({type(exc).__name__})")
        messages = data.get("messages") if isinstance(data, dict) else None
        if status == 200 and isinstance(messages, list) and messages:
            return Answer.done()
        return Answer.failed(f"WhatsApp answered {_reason(data, status)}")


class FileCalendar(MemoryCalendar):
    """The stand-in calendar, kept in a JSON file, for a server with no Google Calendar for a business: each call
    (its own process on Linux) and a restart see the same bookings. One call at a time (README), so no locking;
    each write replaces the file whole."""

    def __init__(self, path: Path) -> None:
        super().__init__()
        self.path = Path(path)
        self._ids = (f"file-{uuid.uuid4().hex[:12]}" for _ in iter(int, 1))
        self._load()

    def _load(self) -> Answer | None:
        """The file's bookings, read again; an answer ``failed`` when the file cannot be read (it is left as it is,
        for someone to look at, and nothing is written over it)."""
        try:
            rows = json.loads(self.path.read_text(encoding="utf-8"))
            events = {}
            for row in rows:
                row = {**row, "start": datetime.fromisoformat(row["start"]), "end": datetime.fromisoformat(row["end"])}
                events[row["id"]] = Appointment(**row)
        except FileNotFoundError:
            events = {}
        except (OSError, ValueError, TypeError, KeyError) as exc:
            logger.error(f"The calendar file {self.path} cannot be read ({type(exc).__name__}); nothing is booked")
            return Answer.failed(f"the calendar file cannot be read ({type(exc).__name__})")
        self.events = events
        return None

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        rows = [{**asdict(a), "start": a.start.isoformat(), "end": a.end.isoformat()} for a in self.events.values()]
        staged = self.path.with_suffix(".tmp")
        staged.write_text(json.dumps(rows, indent=1), encoding="utf-8")
        os.replace(staged, self.path)

    async def busy(self, start: datetime, end: datetime) -> list[Busy] | Answer:
        return self._load() or await super().busy(start, end)

    async def find(self, phone: str, start: datetime, end: datetime) -> list[Appointment] | Answer:
        return self._load() or await super().find(phone, start, end)

    async def create(self, appointment: Appointment) -> tuple[Answer, str]:
        if (broken := self._load()) is not None:
            return broken, ""
        answer, event_id = await super().create(appointment)
        if answer.status == "done":
            self._save()
        return answer, event_id

    async def update(self, appointment: Appointment) -> Answer:
        if (broken := self._load()) is not None:
            return broken
        answer = await super().update(appointment)
        if answer.status == "done":
            self._save()
        return answer


# --- which connectors a call gets

_calendars: dict[tuple[str, str], GoogleCalendar] = {}  # one per key file and calendar, for the server's life


def desk_view(settings: Settings, job_id: str, business_id: str) -> dict[str, Any] | None:
    """The settings view of a front-desk call (None for other jobs): the real connectors the settings allow."""
    if job_id != FRONT_DESK:
        return None
    view: dict[str, Any] = {}
    calendar_id = settings.calendars.get(business_id)
    if calendar_id and settings.google_key_file:
        key = (str(settings.google_key_file), calendar_id)
        if key not in _calendars:
            try:
                _calendars[key] = GoogleCalendar(_credentials(Path(settings.google_key_file)), calendar_id)
            except Exception as exc:
                logger.error(f"The Google Calendar for {business_id} cannot be used ({type(exc).__name__}: {exc}); "
                             "the calendar kept in memory is used")
        if key in _calendars:
            view["calendar"] = _calendars[key]
    if "calendar" not in view:
        view["calendar"] = FileCalendar(Path(settings.reports_dir) / "front-desk" / f"{business_id}.json")
    if settings.whatsapp_token and settings.whatsapp_phone_id:
        view["messenger"] = WhatsAppMessenger(settings.whatsapp_token, settings.whatsapp_phone_id)
        if settings.staff_whatsapp:
            view["staff_number"] = settings.staff_whatsapp
    return view


def setup_note(settings: Settings) -> str:
    """One line for the log at start: what the front desk is connected to (no key or token in it)."""
    if settings.calendars and settings.google_key_file:
        calendars = "Google Calendar for " + ", ".join(sorted(settings.calendars))
    elif settings.calendars:
        calendars = f"calendars kept in {Path(settings.reports_dir).as_posix()}/front-desk/ (ORDER_AGENT_GOOGLE_KEY_FILE not set)"
    else:
        calendars = f"calendars kept in {Path(settings.reports_dir).as_posix()}/front-desk/ (ORDER_AGENT_CALENDARS not set)"
    if settings.whatsapp_token and settings.whatsapp_phone_id:
        whatsapp = "WhatsApp set up, " + (f"staff number {masked(settings.staff_whatsapp)}" if settings.staff_whatsapp
                                          else "no staff number: questions cannot be passed on")
    else:
        whatsapp = "WhatsApp not set up: messages are reported as not sent"
    return f"Front desk: {calendars}; {whatsapp}"
