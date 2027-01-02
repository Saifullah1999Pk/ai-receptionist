"""A front-desk business (spec 023): its folder's header, its practice details and its policies.

``load_business(folder)`` reads ``vertical.yaml`` (``job: front_desk``), the details file it names (a practice:
providers, services, fees, hours, address, emergency number) and the policies file, and checks them; any mistake raises
``PracticeError`` with the folder, the file and the field named (FR-002), so a wrong file stops the agent from
starting. Money is ``Decimal``. Times are in the practice's own time zone.

Which capabilities exist is the jobs' business: the loader checks only that some are named.
"""

from __future__ import annotations

import re
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from order_agent.model.matching import normalise
from order_agent.model.package import PackageError, package_folders, read_header, read_model
from order_agent.model.phone_numbers import whatsapp_number
from order_agent.model.sites import SITES_FILE, Sites
from order_agent.model.vertical import Policies

FRONT_DESK = "front_desk"
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
DAY_NAMES = dict(zip(WEEKDAYS, ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")))
_ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_RANGE = re.compile(r"^\s*([01]?\d|2[0-3]):([0-5]\d)\s*-\s*([01]?\d|2[0-3]):([0-5]\d)\s*$")
# Words that say nothing about which provider or service is meant
_FILLER = frozenset({"dr", "provider", "the", "a", "an", "with", "see", "sahab", "sahib", "madam", "sir", "appointment",
                     "for", "my", "to", "s", "please"})

Range = tuple[time, time]


class PracticeError(PackageError):
    """A front-desk folder that cannot be used, and why."""


def _exact(value: Any) -> Any:
    return Decimal(str(value)) if isinstance(value, float) else value


def _range(value: Any) -> Range:
    match = _RANGE.match(value) if isinstance(value, str) else None
    if match is None:
        raise ValueError(f"{value!r} is not a time range like 10:00-14:00")
    start, end = time(int(match[1]), int(match[2])), time(int(match[3]), int(match[4]))
    if end <= start:
        raise ValueError(f"{value!r} ends before it starts")
    return start, end


def _weekly(value: Any, *, several: bool) -> Any:
    if not isinstance(value, dict):
        return value
    unknown = [day for day in value if day not in WEEKDAYS]
    if unknown:
        raise ValueError(f"{', '.join(map(str, unknown))}: not a day (use {', '.join(WEEKDAYS)})")
    weekly = {}
    for day, ranges in value.items():
        ranges = (ranges if isinstance(ranges, list) else [ranges]) if several else [ranges]
        parsed = sorted(_range(r) for r in ranges)
        for (_, end), (start, _) in zip(parsed, parsed[1:]):
            if start < end:
                raise ValueError(f"{day}: the hours overlap")
        weekly[day] = tuple(parsed)
    return weekly


def _words(*texts: str) -> frozenset[str]:
    return frozenset().union(*(normalise(t) for t in texts)) - _FILLER


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Emergency(_Strict):
    number: str = Field(min_length=1)
    words: tuple[str, ...] = Field(min_length=1)


class Provider(_Strict):
    id: str
    name: str = Field(min_length=1)
    also: tuple[str, ...] = ()
    role: str = Field(min_length=1)
    fee: Decimal = Field(gt=0)
    hours: dict[str, tuple[Range, ...]]

    _id = field_validator("id")(lambda cls, v: _checked_id(v))
    _fee = field_validator("fee", mode="before")(lambda cls, v: _exact(v))
    _hours = field_validator("hours", mode="before")(lambda cls, v: _weekly(v, several=True))

    def words(self) -> frozenset[str]:
        return _words(self.name, *self.also, self.role)


class Service(_Strict):
    id: str
    name: str = Field(min_length=1)
    minutes: int = Field(ge=5, le=240)
    providers: tuple[str, ...] = Field(min_length=1)
    fee: Decimal | None = Field(default=None, gt=0)

    _id = field_validator("id")(lambda cls, v: _checked_id(v))
    _fee = field_validator("fee", mode="before")(lambda cls, v: _exact(v))

    def words(self) -> frozenset[str]:
        return _words(self.name, self.id.replace("-", " "))


class Booking(_Strict):
    notice_minutes: int = Field(default=60, ge=0, le=7 * 24 * 60)
    days_ahead: int = Field(default=14, ge=1, le=90)


def _checked_id(value: str) -> str:
    if not _ID.match(value):
        raise ValueError(f"id {value!r} must be lowercase letters and digits joined by '-'")
    return value


class Practice(_Strict):
    id: str
    name: str = Field(min_length=1)
    sample: bool = False
    address: str = Field(min_length=1)
    phone: str = Field(min_length=1)
    staff_whatsapp: str | None = None  # spec 025: where this business's callers' questions go; +923XXXXXXXXX
    timezone: str
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    provider_word: str = Field(default="provider", min_length=1)  # what the people on ``providers`` are called: doctor, dentist
    hours: dict[str, tuple[Range, ...]] = Field(default_factory=dict)
    emergency: Emergency
    providers: tuple[Provider, ...] = Field(min_length=1)
    services: tuple[Service, ...] = Field(min_length=1)
    booking: Booking = Booking()

    _hours = field_validator("hours", mode="before")(lambda cls, v: _weekly(v, several=False))

    @field_validator("staff_whatsapp", mode="before")
    @classmethod
    def _staff(cls, value: Any) -> Any:
        if value is None:
            return None
        number = whatsapp_number(value) if isinstance(value, str) else None
        if number is None:
            raise ValueError(f"{value!r} is not a Pakistani mobile number (like 0300 1234567)")
        return number

    @field_validator("timezone")
    @classmethod
    def _zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError, OSError):  # OSError: a name the system cannot open as a file (the review)
            raise ValueError(f"{value!r} is not a time zone (like Asia/Karachi)") from None
        return value

    @model_validator(mode="after")
    def _references(self) -> Practice:
        for kind, things in (("provider", self.providers), ("service", self.services)):
            seen: set[str] = set()
            for thing in things:
                if thing.id in seen:
                    raise ValueError(f"the {kind} id {thing.id} is used twice")
                seen.add(thing.id)
        providers = {d.id for d in self.providers}
        for service in self.services:
            missing = [d for d in service.providers if d not in providers]
            if missing:
                raise ValueError(f"the service {service.id} names a provider that does not exist: {', '.join(missing)}")
        return self

    @property
    def zone(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    # --- finding things

    def find_providers(self, query: str) -> list[Provider]:
        """The providers whose name, other words or role hold every telling word of the query."""
        wanted = _words(query)
        return [d for d in self.providers if wanted and wanted <= d.words()]

    def find_services(self, query: str) -> list[Service]:
        wanted = _words(query)
        return [s for s in self.services if wanted and wanted <= s.words()]

    def provider(self, key: str) -> Provider | None:
        """A provider by id, or by words that fit only one."""
        found = next((d for d in self.providers if d.id == key.strip()), None)
        if found is None and len(matches := self.find_providers(key)) == 1:
            found = matches[0]
        return found

    def service(self, key: str) -> Service | None:
        found = next((s for s in self.services if s.id == key.strip()), None)
        if found is None and len(matches := self.find_services(key)) == 1:
            found = matches[0]
        return found

    # --- money and time

    def fee_of(self, service_id: str, provider_id: str) -> Decimal:
        """A visit's fee: the service's own, else the provider's."""
        service, provider = self.service(service_id), self.provider(provider_id)
        if service is None or provider is None:
            raise KeyError(f"no {service_id} with {provider_id}")
        return service.fee if service.fee is not None else provider.fee

    def fees(self) -> set[Decimal]:
        return {d.fee for d in self.providers} | {s.fee for s in self.services if s.fee is not None}

    def working_hours(self, provider_id: str, day: date) -> list[tuple[datetime, datetime]]:
        """The provider's hours on that day, as times in the practice's zone."""
        provider = self.provider(provider_id)
        if provider is None:
            return []
        ranges = provider.hours.get(WEEKDAYS[day.weekday()], ())
        return [(datetime.combine(day, start, self.zone), datetime.combine(day, end, self.zone)) for start, end in ranges]

    def desk_open(self, moment: datetime) -> bool:
        local = moment.astimezone(self.zone)
        return any(start <= local.time() < end for start, end in self.hours.get(WEEKDAYS[local.weekday()], ()))


class DeskLimits(_Strict):
    max_call_minutes: float = Field(gt=0)
    answer_seconds: float = Field(gt=0)


class DeskPolicies(Policies):
    limits: DeskLimits  # the front desk's limits, not the shop's


class _DeskPackage(_Strict):
    id: str
    kind: str = Field(min_length=1)
    job: Literal["front_desk"]
    capabilities: tuple[str, ...] = Field(min_length=1)
    details: str
    policies: str


class Business(BaseModel):
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)
    id: str
    kind: str
    job: str
    capabilities: tuple[str, ...]
    practice: Practice
    policies: DeskPolicies
    folder: Path
    allowed_sites: tuple[str, ...] = ()  # spec 026: websites that may start its calls with the widget


def _read(folder: Path, name: str, model: type[BaseModel]) -> Any:
    return read_model(folder, name, model, PracticeError)


def load_business(folder: Path) -> Business:
    folder = Path(folder)
    package: _DeskPackage = _read(folder, "vertical.yaml", _DeskPackage)
    practice: Practice = _read(folder, package.details, Practice)
    policies: DeskPolicies = _read(folder, package.policies, DeskPolicies)
    if practice.id != package.id:
        raise PracticeError(f"{folder.name}/{package.details}: id {practice.id!r} is not the package's id {package.id!r}")
    sites = _read(folder, SITES_FILE, Sites).allowed_sites if (folder / SITES_FILE).is_file() else ()
    return Business(id=package.id, kind=package.kind, job=package.job, capabilities=package.capabilities,
                    practice=practice, policies=policies, folder=folder, allowed_sites=sites)


def missing_parts(raw: Any) -> list[str]:
    """What an unfinished practice file still lacks before the agent can offer it (spec 025 FR-002): an address, a
    phone number, a provider, a service; only those missing, in that order."""
    raw = raw if isinstance(raw, dict) else {}
    missing = [label for key, label in (("address", "an address"), ("phone", "a phone number"))
               if not isinstance(raw.get(key), str) or not raw[key].strip()]
    missing += [label for key, label in (("providers", "a provider"), ("services", "a service"))
                if not isinstance(raw.get(key), list) or not raw[key]]
    return missing


def list_businesses(root: Path = Path("verticals"), job: str = FRONT_DESK) -> list[Business]:
    """Every front-desk folder under ``root``, by id."""
    found = [load_business(folder) for folder in package_folders(root) if read_header(folder).job == job]
    return sorted(found, key=lambda b: b.id)
