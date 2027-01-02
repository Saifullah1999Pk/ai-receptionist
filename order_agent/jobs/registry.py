"""The job registry: which jobs a call page offers, the data it shows before a call, and how a call request
becomes a job (spec 011, data-model.md JobDescriptor and CallRequest, contracts/page-data.md).

Framework-free like every job: a head asks the registry, the registry never imports a head or config. Adding a job
is one more descriptor here plus its package under jobs/.
"""

from collections.abc import Callable, Mapping
import os
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from loguru import logger

from order_agent.controller.job import Job
from order_agent.jobs.capabilities.connectors import DeskConnectors, MemoryCalendar, NoMessenger
from order_agent.jobs.capabilities.practice_info import week_text
from order_agent.jobs.front_desk.job import FrontDeskJob
from order_agent.jobs.help_line.job import HelpLineJob
from order_agent.jobs.restaurant_order.job import RestaurantOrderJob
from order_agent.jobs.restaurant_order.page import restaurant_for_page
from order_agent.jobs.restaurant_order.request import menu_request
from order_agent.jobs.restaurant_order.result import rupees
from order_agent.jobs.talk_to_order.job import TalkToOrderJob
from order_agent.model.package import package_folders, read_header
from order_agent.model.practice import FRONT_DESK, Business, list_businesses, load_business
from order_agent.model.restaurant import GoalInput, Restaurant, brief_from_restaurant, list_restaurants
from order_agent.model.vertical import Vertical, VerticalError, list_verticals, load_vertical


@dataclass(frozen=True)
class CallRequest:
    """One validated call request: the job, the page's choice (restaurant job: the restaurant id) and the job's
    own fields (restaurant job: the GoalInput fields as the page sends them, amounts as strings, times as HH:MM)."""

    job_id: str
    choice_id: str
    fields: dict = field(default_factory=dict)


@dataclass(frozen=True)
class JobDescriptor:
    """What the page and the heads know about one job.

    page_data(now) -> the pre-call panel (contracts/page-data.md); parse_request(body, now) -> CallRequest, or a
    plain ValueError; create(request, now, settings_view) -> the Job for one call. settings_view: the read-only
    settings a job may need (the restaurant job needs none; the help line: ``speaks_first``, ``reach_person``)."""

    job_id: str
    title: str
    help: str
    page_data: Callable[[datetime | None], dict]
    parse_request: Callable[[dict, datetime | None], CallRequest]
    create: Callable[[CallRequest, datetime, Mapping[str, Any] | None], Job]
    on_call_page: bool = True  # False: started from elsewhere (the talk-to-order widget), not offered on the call page


# --- the restaurant order job

RESTAURANT_ORDER = "restaurant_order"
RESTAURANT_TITLE = "Order from a restaurant"
RESTAURANT_HELP = "You play the restaurant. The agent calls to order."
SAMPLE_LABEL = "Sample menu, not the restaurant's real menu or prices"  # the Pipecat page's wording

# The page's form, with the same limits as GoalInput (a test compares them).
RESTAURANT_FIELDS = (
    {"name": "what", "label": "What to order", "type": "text", "max": 300, "default_from": "choice"},
    {"name": "budget_pkr", "label": "Budget (Rs)", "type": "number", "max": 100000},
    {"name": "avoid", "label": "Avoid", "type": "list", "max_items": 10, "max_length": 40},
    {"name": "deliver_by", "label": "Deliver by", "type": "time"},
)


def _restaurant_choice(page: dict) -> dict:
    """One restaurant_for_page() entry as a generic page choice: its menu as sections, its fees as facts."""
    return {
        "id": page["id"],
        "name": page["name"],
        "subtitle": page["cuisine"],
        "label": SAMPLE_LABEL if page["sample"] else "",
        "sections": page["menu"],
        "facts": [
            {"label": "Delivery fee", "value": rupees(Decimal(page["delivery_fee_pkr"]))},
            {"label": "Tax", "value": rupees(Decimal(page["tax_pkr"]))},
            {"label": "Minimum order", "value": rupees(Decimal(page["minimum_order_pkr"]))},
            {"label": "Delivery time", "value": f"about {page['delivery_minutes']} minutes"},
        ],
    }


def _goal_fields(goal: GoalInput) -> dict:
    return {
        "what": goal.what,
        "budget_pkr": format(goal.budget_pkr, "f"),
        "avoid": list(goal.avoid),
        "deliver_by": goal.deliver_by.strftime("%H:%M"),
    }


class _RestaurantOrder:
    def __init__(self, restaurants_dir: Path) -> None:
        self.restaurants_dir = restaurants_dir

    def page_data(self, now: datetime | None = None) -> dict:
        pages = [restaurant_for_page(r, now) for r in list_restaurants(self.restaurants_dir)]
        return {
            "job_id": RESTAURANT_ORDER,
            "title": RESTAURANT_TITLE,
            "help": RESTAURANT_HELP,
            "choices": [_restaurant_choice(page) for page in pages],
            "fields": [dict(f) for f in RESTAURANT_FIELDS],
            "defaults": {page["id"]: page["goal"] for page in pages},
        }

    def parse_request(self, body: dict, now: datetime | None = None) -> CallRequest:
        """The restaurant and goal, checked by menu_request (its plain refusals, incl. a deliver-by too soon)."""
        choice_id = body.get("choice_id")
        if not isinstance(choice_id, str) or not choice_id:
            raise ValueError("the call request has no choice_id")
        restaurant, goal = menu_request({"restaurant_id": choice_id, "goal": body.get("fields")},
                                        self.restaurants_dir, now=now)
        return CallRequest(job_id=RESTAURANT_ORDER, choice_id=restaurant.id, fields=_goal_fields(goal))

    def create(self, request: CallRequest, now: datetime, settings_view: Mapping[str, Any] | None = None) -> Job:
        """The job for one call: a menu-mode brief for the restaurant and goal, its menu names as Whisper hints."""
        restaurant = self._restaurant(request.choice_id)
        goal = GoalInput.model_validate(request.fields)
        return RestaurantOrderJob(brief_from_restaurant(restaurant, goal, now), restaurant.item_names(), now=now)

    def _restaurant(self, restaurant_id: str) -> Restaurant:
        return _find_restaurant(self.restaurants_dir, restaurant_id)


def _find_restaurant(restaurants_dir: Path, restaurant_id: str) -> Restaurant:
    found = next((r for r in list_restaurants(restaurants_dir) if r.id == restaurant_id), None)
    if found is None:
        raise ValueError(f"unknown restaurant: {restaurant_id!r}")
    return found


# --- the restaurant help line (spec 011 Stage 2)

HELP_LINE = "help_line"
HELP_LINE_TITLE = "Restaurant help line"
HELP_LINE_HELP = "You call the restaurant and ask about its menu. The agent answers from the menu."


class _HelpLine:
    """Pick a restaurant, see its menu, press Call: the same choices as the restaurant job, no fields."""

    def __init__(self, restaurants_dir: Path) -> None:
        self.restaurants_dir = restaurants_dir

    def page_data(self, now: datetime | None = None) -> dict:
        choices = [_restaurant_choice(restaurant_for_page(r, now)) for r in list_restaurants(self.restaurants_dir)]
        return {
            "job_id": HELP_LINE,
            "title": HELP_LINE_TITLE,
            "help": HELP_LINE_HELP,
            "choices": choices,
            "fields": [],
            "defaults": {choice["id"]: {} for choice in choices},
        }

    def parse_request(self, body: dict, now: datetime | None = None) -> CallRequest:
        choice_id = body.get("choice_id")
        if not isinstance(choice_id, str) or not choice_id:
            raise ValueError("the call request has no choice_id")
        if body.get("fields") not in (None, {}):
            raise ValueError("the help line takes no fields")
        restaurant = _find_restaurant(self.restaurants_dir, choice_id)
        return CallRequest(job_id=HELP_LINE, choice_id=restaurant.id, fields={})

    def create(self, request: CallRequest, now: datetime, settings_view: Mapping[str, Any] | None = None) -> Job:
        """In the settings view: ``speaks_first``, the agent greets a caller who is waiting to be greeted; ``reach_person``,
        how the head connects a caller with a person (controller/job.py)."""
        view = settings_view or {}
        return HelpLineJob(_find_restaurant(self.restaurants_dir, request.choice_id),
                           speaks_first=bool(view.get("speaks_first")), reach_person=view.get("reach_person"))


# --- talk to order (spec 015): started from a shop's widget, not from the call page

TALK_TO_ORDER = "talk_to_order"
TALK_TO_ORDER_TITLE = "Talk to order"
TALK_TO_ORDER_HELP = "You are a customer on the shop's website. Say what you would like; it goes in the website's cart."


def _money(amount: Decimal) -> str:
    return f"{amount.normalize():f}"


def _shop_choice(shop: Vertical) -> dict:
    """One shop as a page reads it: its catalogue by section (amounts as strings), and its facts."""
    menu = shop.catalogue
    sections = [{"name": section.name, "items": [
        {"id": item.id, "name": item.name, "description": item.description,
         "sizes": None if item.sizes is None else {size: _money(price) for size, price in item.sizes.items()},
         "price": None if item.price is None else _money(item.price), "toppings": item.toppings}
        for item in section.items]} for section in menu.sections]
    hours = menu.opening_hours
    return {
        "id": shop.id,
        "name": menu.name,
        "subtitle": shop.kind,
        "label": "A made-up shop and menu" if menu.sample else "",
        "currency": menu.currency,
        "sections": sections,
        "toppings": [{"id": t.id, "name": t.name, "price": _money(t.price)} for t in menu.toppings],
        "facts": [
            {"label": "Delivery fee", "value": f"{_money(menu.fees.delivery)} {menu.currency}"},
            {"label": "Minimum order", "value": f"{_money(menu.minimum_order)} {menu.currency}"},
            {"label": "Delivery time", "value": f"about {menu.delivery_minutes} minutes"},
            {"label": "Open", "value": "All day" if hours.all_day
             else f"{hours.opens:%H:%M} to {hours.closes:%H:%M} ({menu.timezone})"},
        ],
    }


class _NoCart:
    async def submit(self, order):  # pragma: no cover - never called
        raise AssertionError("a check builds the job, it sends nothing")


def _sample_ids(verticals_dir: Path) -> set[str]:
    """The ids of every sample, of both kinds: a shops-folder folder may not take one (the review of 2027-01-02)."""
    return {read_header(f).id for f in package_folders(verticals_dir)} if verticals_dir.is_dir() else set()


class _TalkToOrder:
    """The samples (the repository's ``verticals/``, strict: a broken one stops the start, FR-009 of spec 015) and the
    shops folder the admin panel edits (spec 021): there each shop loads on its own, and one that fails, or whose id is
    taken, is skipped, with its reason kept for the admin (FR-008)."""

    def __init__(self, verticals_dir: Path, shops_dir: Path) -> None:
        self.verticals_dir = verticals_dir
        self.shops_dir = shops_dir
        self._logged: set[tuple[str, str]] = set()

    def _samples(self) -> list[Vertical]:
        return list_verticals(self.verticals_dir) if self.verticals_dir.is_dir() else []

    def _folder_shops(self, taken: set[str]) -> tuple[list[Vertical], dict[str, str]]:
        shops: list[Vertical] = []
        problems: dict[str, str] = {}
        folders = sorted(p.parent for p in self.shops_dir.glob("*/vertical.yaml")) if self.shops_dir.is_dir() else []
        for folder in folders:
            try:
                job = read_header(folder).job
                if job == FRONT_DESK:
                    continue  # the front desk's (spec 025 FR-010): neither a shop nor a broken one
                if job not in KNOWN_JOBS:
                    raise ValueError(f"job {job!r} does not exist (the jobs are: {', '.join(KNOWN_JOBS)})")
                shop = load_vertical(folder)
                TalkToOrderJob(shop, _NoCart())  # the agent's start check, per shop: one that fails is skipped
            except Exception as exc:  # noqa: BLE001 - anything one shop's files do must not stop the others (FR-008)
                problems[folder.name] = str(exc) or type(exc).__name__
                continue
            if shop.id in taken:
                problems[folder.name] = f"the id {shop.id!r} is already used by another shop"
                continue
            taken.add(shop.id)
            shops.append(shop)
        for shop_id, reason in problems.items():
            if (shop_id, reason) not in self._logged:  # shops are read on every request: log each problem once
                self._logged.add((shop_id, reason))
                logger.warning(f"Shop {shop_id!r} in {self.shops_dir} is skipped: {reason}")
        return shops, problems

    def _shops(self) -> list[Vertical]:
        samples = self._samples()
        shops, _ = self._folder_shops(_sample_ids(self.verticals_dir))
        return sorted([*samples, *shops], key=lambda v: v.id)

    def shop_sites(self, shop_id: str) -> tuple[str, ...]:
        """The websites that may start calls for the shop (spec 024); none for a shop that does not exist."""
        return next((s.allowed_sites for s in self._shops() if s.id == shop_id), ())

    def any_shop_site(self, origin: str) -> bool:
        """Exactly as the browser sent it: the lists are kept as browsers write Origin (the review of 2027-01-02)."""
        return any(origin in s.allowed_sites for s in self._shops())

    def problems(self) -> dict[str, str]:
        """The shops in the shops folder that are skipped, by folder name, with the reason."""
        return self._folder_shops(_sample_ids(self.verticals_dir))[1]

    def page_data(self, now: datetime | None = None) -> dict:
        shops = self._shops()
        return {
            "job_id": TALK_TO_ORDER,
            "title": TALK_TO_ORDER_TITLE,
            "help": TALK_TO_ORDER_HELP,
            "choices": [_shop_choice(shop) for shop in shops],
            "fields": [],
            "defaults": {shop.id: {} for shop in shops},
        }

    def check(self) -> None:
        """Every package loads, and its job could be built (its capabilities exist, every enforced policy is checked):
        ValueError otherwise, so a wrong file stops the agent from starting (FR-009, FR-013, FR-016)."""

        for shop in self._samples():  # the shops folder's were checked, one by one, as they were read
            TalkToOrderJob(shop, _NoCart())

    def shop(self, shop_id: str) -> Vertical:
        found = next((s for s in self._shops() if s.id == shop_id), None)
        if found is None:
            raise ValueError(f"unknown shop: {shop_id!r}")
        return found

    def parse_request(self, body: dict, now: datetime | None = None) -> CallRequest:
        choice_id = body.get("choice_id")
        if not isinstance(choice_id, str) or not choice_id:
            raise ValueError("the call request has no choice_id")
        if body.get("fields") not in (None, {}):
            raise ValueError("talk to order takes no fields")
        return CallRequest(job_id=TALK_TO_ORDER, choice_id=self.shop(choice_id).id, fields={})

    def create(self, request: CallRequest, now: datetime, settings_view: Mapping[str, Any] | None = None) -> Job:
        """In the settings view: ``connector``, how the head passes a confirmed order to the website (an
        OrderConnector). The job keeps its own clock: opening hours are the shop's, in its own time zone."""
        connector = (settings_view or {}).get("connector")
        if connector is None:
            raise ValueError("talk to order needs a connector to the website's cart")
        return TalkToOrderJob(self.shop(request.choice_id), connector)


# --- the front desk (spec 023): a business's phone line, from its folder in verticals/ or the shops folder (spec 025)

FRONT_DESK_TITLE = "Call a business's front desk"
FRONT_DESK_HELP = "You call the business. The agent answers, books and changes appointments, and passes questions on."
KNOWN_JOBS = (TALK_TO_ORDER, FRONT_DESK)  # the jobs a business folder may name


def _business_choice(business: Business) -> dict:
    """One business as the call page reads it: its providers and services as sections, its details as facts."""
    practice = business.practice

    def service(s) -> dict:
        """Its own fee, else its providers' (the lowest, marked "from", when they differ): the page shows a price."""
        fees = {s.fee} if s.fee is not None else {practice.provider(p).fee for p in s.providers}
        name = f"{s.name} ({s.minutes} minutes{', from' if len(fees) > 1 else ''})"
        return {"name": name, "price_pkr": _money(min(fees))}

    providers = [{"name": f"{p.name}, {p.role}: {week_text(p.hours)}", "price_pkr": _money(p.fee)} for p in practice.providers]
    services = [service(s) for s in practice.services]
    return {
        "id": business.id,
        "name": practice.name,
        "subtitle": business.kind,
        "label": "A made-up business, doctors and fees" if practice.sample else "",
        "sections": [{"name": f"{practice.provider_word.capitalize()}s", "items": providers},
                     {"name": "Services", "items": services}],
        "facts": [{"label": "Address", "value": practice.address}, {"label": "Phone", "value": practice.phone},
                  {"label": "Front desk", "value": week_text(practice.hours)}],
    }


class _FrontDesk:
    """The samples (the repository's ``verticals/``, strict: a broken one stops the start) and the shops folder the
    admin panel edits (spec 025): there each business loads on its own, and one that fails, is not finished, or whose
    id a sample uses is skipped, with its reason kept for the admin (FR-009)."""

    def __init__(self, verticals_dir: Path, shops_dir: Path | None = None,
                 clock: Callable[[], datetime] | None = None) -> None:
        self.verticals_dir = verticals_dir
        self.shops_dir = shops_dir
        self.clock = clock  # None: the real clock (tests give a fixed one)
        self._calendars: dict[str, MemoryCalendar] = {}  # a stand-in calendar per business, for the server's life
        self._logged: set[tuple[str, str]] = set()

    def _samples(self) -> list[Business]:
        return list_businesses(self.verticals_dir, FRONT_DESK) if self.verticals_dir.is_dir() else []

    def _folder_businesses(self, taken: set[str]) -> tuple[list[Business], dict[str, str]]:
        found: list[Business] = []
        problems: dict[str, str] = {}
        folders = package_folders(self.shops_dir) if self.shops_dir is not None and self.shops_dir.is_dir() else []
        for folder in folders:
            try:
                if read_header(folder).job != FRONT_DESK:
                    continue  # talk to order's, which reports its own problems
            except Exception:  # noqa: BLE001 - a header that cannot be read is reported by talk to order
                continue
            try:
                business = load_business(folder)
                FrontDeskJob(business, DeskConnectors(MemoryCalendar(), NoMessenger(), None))  # the agent's check
            except Exception as exc:  # noqa: BLE001 - one business's files must not stop the others (FR-009)
                problems[folder.name] = str(exc) or type(exc).__name__
                continue
            if business.id in taken:
                problems[folder.name] = f"the id {business.id!r} is already used by another business"
                continue
            taken.add(business.id)
            found.append(business)
        for business_id, reason in problems.items():
            if (business_id, reason) not in self._logged:  # read on every request: log each problem once
                self._logged.add((business_id, reason))
                logger.warning(f"Business {business_id!r} in {self.shops_dir} is skipped: {reason}")
        return found, problems

    def _businesses(self) -> list[Business]:
        samples = self._samples()
        found, _ = self._folder_businesses(_sample_ids(self.verticals_dir))
        return sorted([*samples, *found], key=lambda b: b.id)

    def problems(self) -> dict[str, str]:
        """The front desks in the shops folder that are skipped, by folder name, with the reason."""
        return self._folder_businesses(_sample_ids(self.verticals_dir))[1]

    def sites(self, business_id: str) -> tuple[str, ...]:
        """Spec 026: the websites that may start calls for the business; none for one that does not exist."""
        return next((b.allowed_sites for b in self._businesses() if b.id == business_id), ())

    def any_site(self, origin: str) -> bool:
        return any(origin in b.allowed_sites for b in self._businesses())

    def _is_sample(self, business: Business) -> bool:
        """Read from the repository's samples, not the shops folder: decided by where it was read, not by its file."""
        return Path(business.folder).resolve().parent == Path(self.verticals_dir).resolve()

    def page_data(self, now: datetime | None = None) -> dict:
        businesses = self._businesses()
        return {
            "job_id": FRONT_DESK,
            "title": FRONT_DESK_TITLE,
            "help": FRONT_DESK_HELP,
            "choices": [_business_choice(b) for b in businesses],
            "fields": [],
            "defaults": {b.id: {} for b in businesses},
        }

    def check(self) -> None:
        """Every folder names a job that exists, and every front-desk folder makes its job (FR-002)."""
        if not self.verticals_dir.is_dir():
            return
        for folder in package_folders(self.verticals_dir):
            job = read_header(folder).job
            if job not in KNOWN_JOBS:
                raise ValueError(f"{folder.name}/vertical.yaml: job {job!r} does not exist (the jobs are: "
                                 f"{', '.join(KNOWN_JOBS)})")
        for business in self._samples():  # the shops folder's are checked, one by one, as they are read
            self._job(business, None, datetime.now().astimezone())

    def business(self, business_id: str) -> Business:
        found = next((b for b in self._businesses() if b.id == business_id), None)
        if found is None:
            raise ValueError(f"unknown business: {business_id!r}")
        return found

    def parse_request(self, body: dict, now: datetime | None = None) -> CallRequest:
        choice_id = body.get("choice_id")
        if not isinstance(choice_id, str) or not choice_id:
            raise ValueError("the call request has no choice_id")
        if body.get("fields") not in (None, {}):
            raise ValueError("the front desk takes no fields")
        return CallRequest(job_id=FRONT_DESK, choice_id=self.business(choice_id).id, fields={})

    def _job(self, business: Business, view: Mapping[str, Any] | None, now: datetime) -> FrontDeskJob:
        view = view or {}
        connectors = view.get("connectors")
        if connectors is None:  # the head gave some or none: stand-ins for the rest
            calendar = view.get("calendar") or self._calendars.setdefault(business.id, MemoryCalendar())
            # Spec 025 FR-011: the business's own staff number; the server's only for the samples, so one business's
            # callers never reach another's staff
            staff = business.practice.staff_whatsapp or (view.get("staff_number") if self._is_sample(business) else None)
            connectors = DeskConnectors(calendar, view.get("messenger") or NoMessenger(), staff)
        return FrontDeskJob(business, connectors) if self.clock is None else FrontDeskJob(business, connectors,
                                                                                          clock=self.clock)

    def create(self, request: CallRequest, now: datetime, settings_view: Mapping[str, Any] | None = None) -> Job:
        """In the settings view: ``connectors`` (all of them, a DeskConnectors), or any of ``calendar``, ``messenger``
        and ``staff_number``. What the head does not give: a calendar kept in memory for the server's life, messages
        answered "not set up", nobody to pass questions to. The job keeps its own clock: the business's hours are in its
        own time zone."""
        return self._job(self.business(request.choice_id), settings_view, now)


# --- the registry


class JobRegistry:
    """Every job the call page offers, in the order it shows them."""

    def __init__(self, restaurants_dir: Path = Path("restaurants"), verticals_dir: Path = Path("verticals"),
                 shops_dir: Path | None = None, *, clock: Callable[[], datetime] | None = None) -> None:
        """``shops_dir``: the admin panel's shops (spec 021); by default ORDER_AGENT_SHOPS_DIR, else ``shops``.
        ``clock``: the front desk's, for tests (None: the real clock)."""
        restaurant = _RestaurantOrder(Path(restaurants_dir))
        help_line = _HelpLine(Path(restaurants_dir))
        shops = Path(shops_dir) if shops_dir is not None else Path(os.getenv("ORDER_AGENT_SHOPS_DIR") or "shops")
        talk = self._talk = _TalkToOrder(Path(verticals_dir), shops)
        desk = self._desk = _FrontDesk(Path(verticals_dir), shops, clock)
        self._descriptors = (
            JobDescriptor(
                job_id=RESTAURANT_ORDER, title=RESTAURANT_TITLE, help=RESTAURANT_HELP,
                page_data=restaurant.page_data, parse_request=restaurant.parse_request, create=restaurant.create,
            ),
            JobDescriptor(
                job_id=HELP_LINE, title=HELP_LINE_TITLE, help=HELP_LINE_HELP,
                page_data=help_line.page_data, parse_request=help_line.parse_request, create=help_line.create,
            ),
            JobDescriptor(
                job_id=TALK_TO_ORDER, title=TALK_TO_ORDER_TITLE, help=TALK_TO_ORDER_HELP,
                page_data=talk.page_data, parse_request=talk.parse_request, create=talk.create, on_call_page=False,
            ),
            JobDescriptor(
                job_id=FRONT_DESK, title=FRONT_DESK_TITLE, help=FRONT_DESK_HELP,
                page_data=desk.page_data, parse_request=desk.parse_request, create=desk.create,
            ),
        )

    def check(self) -> None:
        """At start: every vertical package can make its job (ValueError with a plain message otherwise)."""
        self._talk.check()
        self._desk.check()

    def call_sites(self, job_id: str, choice_id: str) -> tuple[str, ...]:
        """The websites that may start ``job_id`` calls for ``choice_id``, read afresh: a shop's for talk to order
        (spec 024), a business's for the front desk (spec 026); none for any other job or an unknown choice."""
        if job_id == TALK_TO_ORDER:
            return self._talk.shop_sites(choice_id)
        if job_id == FRONT_DESK:
            return self._desk.sites(choice_id)
        return ()

    def any_call_site(self, origin: str) -> bool:
        """Whether ``origin`` is on any list of either kind (the browser's preflight names no business)."""
        return self._talk.any_shop_site(origin) or self._desk.any_site(origin)

    def descriptors(self) -> tuple[JobDescriptor, ...]:
        return self._descriptors

    def talk_to_order_shop(self, shop_id: str) -> Vertical:
        """A talk-to-order shop by id, a sample or one in the shops folder (ValueError when there is none)."""
        return self._talk.shop(shop_id)

    def shop_problems(self) -> dict[str, str]:
        """The shops folder's shops and front desks that are skipped, with why (spec 021 FR-008, spec 025 FR-009)."""
        return {**self._talk.problems(), **self._desk.problems()}

    def descriptor(self, job_id: str) -> JobDescriptor:
        found = next((d for d in self._descriptors if d.job_id == job_id), None)
        if found is None:
            raise ValueError(f"unknown job: {job_id!r}")
        return found

    def page_data(self, now: datetime | None = None) -> list[dict]:
        """GET /api/livekit/jobs: the pre-call panel of each job the call page offers."""
        return [d.page_data(now) for d in self._descriptors if d.on_call_page]

    def parse_request(self, body: Any, now: datetime | None = None) -> CallRequest:
        """A join request {"job_id", "choice_id", "fields"} as a CallRequest; ValueError with a plain message when
        it is not valid (contracts/join-pass.md 400)."""
        if not isinstance(body, dict):
            raise ValueError("the call request must be an object with job_id, choice_id and fields")
        job_id = body.get("job_id")
        if not isinstance(job_id, str) or not job_id:
            raise ValueError("the call request has no job_id")
        return self.descriptor(job_id).parse_request(body, now)

    def create(self, request: CallRequest, now: datetime, settings_view: Mapping[str, Any] | None = None) -> Job:
        return self.descriptor(request.job_id).create(request, now, settings_view)
