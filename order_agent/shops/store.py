"""The shops the admin panel edits (spec 021): one folder per shop in the shops folder, in the package format the
samples in ``verticals/`` use (``vertical.yaml``, ``menu.yaml``, ``policies.yaml``), plus ``access.yaml`` (the owners'
sign-ins, accounts.py) and ``history/`` (the last menus before each save).

Spec 025: a folder whose ``vertical.yaml`` names the front-desk job is a business with appointments (a clinic, a
dentist): its details file is ``practice.yaml``, checked by the practice model and by building the front-desk job.
Locking, staging, the replace and history are the same for both kinds.

Nothing here knows about the web. Every save builds the whole package in ``.staging/``, checks it as the agent does
when it starts (``load_vertical`` and building the talk-to-order job, or ``load_business`` and the front-desk job), and
only then replaces the files, each with one ``os.replace``: a save that fails a check, or a crash in the middle, leaves
the shop as it was (FR-002, FR-003).
"""

from __future__ import annotations

import copy
import hashlib
import os
import re
import secrets
import shutil
import threading
import time as clock_time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, time, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml

from order_agent.model.package import DEFAULT_JOB, PackageError, read_header
from order_agent.model.practice import FRONT_DESK, list_businesses, load_business, missing_parts
from order_agent.model.sites import SITES_FILE, check_sites
from order_agent.model.vertical import VerticalError, list_verticals, load_vertical

SHOP_ID = re.compile(r"^[a-z0-9_]+$")  # as vertical.py: lowercase letters, digits and "_"
_ITEM_ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")  # as vertical.py
_HISTORY_NAME = re.compile(r"^(?:menu|practice)-\d{8}T\d{12}Z(?:-\d+)?\.yaml$")
_CURRENCY = re.compile(r"^[A-Z]{3}$")
HISTORY_KEPT = 10
MAX_NAME = 80
STAGING = ".staging"
DETAILS = ("name", "fees", "minimum_order", "delivery_minutes", "delivery_areas", "opening_hours", "payment")
ADMIN_ONLY = ("currency", "timezone", "limits")
NEEDS_A_MENU = "needs a menu: add at least one item and save"
TALK = DEFAULT_JOB
JOBS = (TALK, FRONT_DESK)
# Spec 025: a front desk's parts. The owner edits DESK_PARTS; only the admin changes DESK_ADMIN_ONLY.
DESK_DETAILS = ("name", "address", "phone", "staff_whatsapp", "provider_word", "hours")
DESK_PARTS = ("details", "providers", "services", "booking")
DESK_ADMIN_ONLY = ("currency", "timezone", "emergency", "limits")
DESK_CAPABILITIES = ["practice_info", "appointments", "staff_handover", "care_safety"]
_ADMIN_ONLY_WORDS = {"currency": "currency", "timezone": "time zone", "emergency": "emergency number and words",
                     "limits": "limits"}
_PROVIDER_WORD = re.compile(r"^[a-z][a-z ]{0,29}$")
REPLACE_TRIES = 5  # Windows refuses to replace a file another process has open for a moment: try again
REPLACE_WAIT_SECS = 0.2


class StoreError(ValueError):
    """What the store cannot do, in words a shop owner can act on."""


class Stale(StoreError):
    """The shop changed since the page read it: reload, then change it again."""


@dataclass(frozen=True)
class ShopEntry:
    id: str
    name: str
    editable: bool
    error: str = ""  # why the agent does not offer it now; empty when it does
    job: str = TALK  # spec 025: talk_to_order (a menu) or front_desk (appointments)


@dataclass(frozen=True)
class ShopView:
    id: str
    editable: bool
    currency: str
    timezone: str
    version: str  # SHA-256 of menu.yaml: a save names the version it started from
    details: dict[str, Any] = field(default_factory=dict)
    sections: list[dict[str, Any]] = field(default_factory=list)
    toppings: list[dict[str, Any]] = field(default_factory=list)
    limits: dict[str, Any] = field(default_factory=dict)
    sites: list[str] = field(default_factory=list)  # spec 024: the websites that may use the shop's widget
    job: str = TALK


@dataclass(frozen=True)
class DeskView:
    """A front desk as the panel reads it (spec 025 data-model.md)."""

    id: str
    editable: bool
    currency: str
    timezone: str
    version: str  # SHA-256 of practice.yaml
    details: dict[str, Any] = field(default_factory=dict)
    providers: list[dict[str, Any]] = field(default_factory=list)
    services: list[dict[str, Any]] = field(default_factory=list)
    booking: dict[str, Any] = field(default_factory=dict)
    emergency: dict[str, Any] = field(default_factory=dict)
    limits: dict[str, Any] = field(default_factory=dict)
    sites: list[str] = field(default_factory=list)  # spec 026: the websites that may use its widget
    job: str = FRONT_DESK


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _version(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _plain(value: Any) -> Any:
    """What YAML can write: Decimal as an int when whole (else its exact digits, as text), times as "HH:MM"."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else str(value)
    if isinstance(value, time):
        return value.strftime("%H:%M")
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


def _hhmm(value: Any) -> Any:
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 24 * 60:  # YAML's 10:00 is 600
        return f"{value // 60:02d}:{value % 60:02d}"
    return value


def _dump(data: dict[str, Any]) -> bytes:
    return yaml.safe_dump(_plain(data), sort_keys=False, allow_unicode=True).encode("utf-8")


def _load(path: Path) -> dict[str, Any]:
    """A YAML file that holds fields; StoreError with a plain reason otherwise (unreadable, not UTF-8, a list...)."""
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise StoreError(f"{path.name} cannot be read ({type(exc).__name__})") from None
    return _parse(data, path.name)


def _parse(data: bytes, name: str) -> dict[str, Any]:
    try:
        fields = yaml.safe_load(data.decode("utf-8")) or {}
    except (ValueError, yaml.YAMLError, RecursionError) as exc:  # ValueError: also an impossible date, not UTF-8
        raise StoreError(f"{name} cannot be read ({type(exc).__name__})") from None
    if not isinstance(fields, dict):
        raise StoreError(f"{name} does not hold a shop")
    return fields


def _replace(src: Path, dst: Path) -> None:
    for attempt in range(REPLACE_TRIES):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == REPLACE_TRIES - 1:
                raise
            clock_time.sleep(REPLACE_WAIT_SECS)


def slug(name: str) -> str:
    """An item id from its name, in the id rule: "Green Tea" -> green-tea."""
    text = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return text or "item"


class _NoCart:
    async def submit(self, order):  # pragma: no cover - a check builds the job, it sends nothing
        raise AssertionError("a check sends nothing")


class ShopStore:
    def __init__(self, root: Path, samples: Path, standard_policies: Path,
                 clock: Callable[[], datetime] = _utc_now) -> None:
        self.root = Path(root)
        self.samples = Path(samples)
        self.standard_policies = Path(standard_policies)
        self.clock = clock
        # Requests run in threads: every change to the shops folder (menus, history, new shops, owners) holds this,
        # so two saves from one version cannot both win (the re-review). One web app process. A save may hold it
        # through _replace's short retry waits; only signed-in users can cause that, and they wait their turn.
        self.lock = threading.RLock()

    # --- finding shops

    def _sample_folders(self) -> dict[str, Path]:
        """Every sample by id: the shops and, since spec 025, the front desks."""
        if not self.samples.is_dir():
            return {}
        return {**{v.id: v.folder for v in list_verticals(self.samples)},
                **{b.id: b.folder for b in list_businesses(self.samples)}}

    @staticmethod
    def _kind(folder: Path) -> str:
        """The folder's job; a header that cannot be read is treated as a shop's, whose checks then name the fault."""
        try:
            return read_header(folder).job
        except Exception:  # noqa: BLE001 - any broken header (nested, odd bytes): the shop's checks name it (the re-review)
            return TALK

    @staticmethod
    def _files_of(folder: Path) -> tuple[str, str]:
        """A front desk's details and policies file names, as its vertical.yaml gives them."""
        header = _load(folder / "vertical.yaml")
        return str(header.get("details", "practice.yaml")), str(header.get("policies", "policies.yaml"))

    def _folder(self, shop_id: str) -> Path | None:
        """The shop's own folder in the shops folder; None when the id is unsafe or there is none."""
        if not isinstance(shop_id, str) or not SHOP_ID.fullmatch(shop_id):
            return None
        folder = self.root / shop_id
        return folder if (folder / "vertical.yaml").is_file() else None

    def _find(self, shop_id: str) -> tuple[Path, bool]:
        """(folder, editable): a shop of the shops folder, else a sample; StoreError("no such shop") otherwise."""
        folder = self._folder(shop_id)
        if folder is not None:
            return folder, True
        if isinstance(shop_id, str) and SHOP_ID.fullmatch(shop_id):
            sample = self._sample_folders().get(shop_id)
            if sample is not None:
                return sample, False
        raise StoreError("There is no such shop.")

    def entries(self) -> list[ShopEntry]:
        """Every shop, the samples first (read-only), with why the agent does not offer one (FR-008)."""
        samples = self._sample_folders()
        found = [self._sample_entry(sid, folder) for sid, folder in samples.items()]
        folders = sorted(p for p in self.root.iterdir() if p.is_dir() and not p.name.startswith(".")) \
            if self.root.is_dir() else []
        for folder in folders:
            if not (folder / "vertical.yaml").is_file():
                continue
            if self._kind(folder) == FRONT_DESK:
                found.append(self._desk_entry(folder, samples))
                continue
            try:
                raw = _load(folder / "menu.yaml")
            except StoreError as exc:
                found.append(ShopEntry(folder.name, folder.name, True, str(exc)))
                continue
            name = str(raw.get("name") or folder.name)
            if folder.name in samples:
                found.append(ShopEntry(folder.name, name, False, f"the id {folder.name!r} is already used by a sample"))
            elif not raw.get("sections"):
                found.append(ShopEntry(folder.name, name, True, NEEDS_A_MENU))
            else:
                try:
                    load_vertical(folder)
                    error = ""
                except Exception as exc:  # noqa: BLE001 - shown to the admin, never raised (FR-008)
                    error = str(exc) or type(exc).__name__
                found.append(ShopEntry(folder.name, name, True, error))
        return found

    def _sample_entry(self, sample_id: str, folder: Path) -> ShopEntry:
        if self._kind(folder) == FRONT_DESK:
            details, _ = self._files_of(folder)
            return ShopEntry(sample_id, _load(folder / details).get("name", sample_id), False, job=FRONT_DESK)
        return ShopEntry(sample_id, _load(folder / "menu.yaml").get("name", sample_id), False)

    def _desk_entry(self, folder: Path, samples: dict[str, Path]) -> ShopEntry:
        """A front desk in the shops folder, with why the agent does not offer it (spec 025 FR-002, FR-009). Whatever its
        files hold, it is listed with a reason, never raised: one folder must not hide the list (the re-review)."""
        try:
            return self._checked_desk_entry(folder, samples)
        except Exception as exc:  # noqa: BLE001 - shown to the admin
            return ShopEntry(folder.name, folder.name, True, str(exc) or type(exc).__name__, FRONT_DESK)

    def _checked_desk_entry(self, folder: Path, samples: dict[str, Path]) -> ShopEntry:
        try:
            details, _ = self._files_of(folder)
            raw = _load(folder / details)
        except StoreError as exc:
            return ShopEntry(folder.name, folder.name, True, str(exc), FRONT_DESK)
        name = str(raw.get("name") or folder.name)
        if folder.name in samples:
            return ShopEntry(folder.name, name, False, f"the id {folder.name!r} is already used by a sample", FRONT_DESK)
        missing = missing_parts(raw)
        if missing:
            return ShopEntry(folder.name, name, True,
                             f"needs {_listed(missing)}: add {'them' if len(missing) > 1 else 'it'} and save", FRONT_DESK)
        try:
            self._check_desk(folder.name, folder)
            error = ""
        except Exception as exc:  # noqa: BLE001 - shown to the admin, never raised: one folder must not hide the list (the review)
            error = str(exc) or type(exc).__name__
        return ShopEntry(folder.name, name, True, error, FRONT_DESK)

    # --- reading

    def read(self, shop_id: str) -> ShopView | DeskView:
        folder, editable = self._find(shop_id)
        if self._kind(folder) == FRONT_DESK:
            return self._read_desk(shop_id, folder, editable)
        package = _load(folder / "vertical.yaml")
        menu_path = folder / str(package.get("catalogue", "menu.yaml"))
        try:
            data = menu_path.read_bytes()  # read once: the version and the menu come from the same save
        except OSError:
            raise StoreError(f"{menu_path.name} cannot be read") from None
        raw = _parse(data, menu_path.name)
        policies = _load(folder / str(package.get("policies", "policies.yaml")))
        details = {k: raw.get(k) for k in DETAILS if k in raw}
        if isinstance(details.get("opening_hours"), dict):
            details["opening_hours"] = {k: _hhmm(v) for k, v in details["opening_hours"].items()}
        return ShopView(
            id=shop_id, editable=editable, currency=str(raw.get("currency", "")), timezone=str(raw.get("timezone", "")),
            version=_version(data), details=details, sections=list(raw.get("sections") or []),
            toppings=list(raw.get("toppings") or []), limits=dict(policies.get("limits") or {}),
            sites=self._sites(folder),
        )

    def _read_desk(self, shop_id: str, folder: Path, editable: bool) -> DeskView:
        details_name, policies_name = self._files_of(folder)
        try:
            data = (folder / details_name).read_bytes()  # read once: the version and the practice from the same save
        except OSError:
            raise StoreError(f"{details_name} cannot be read") from None
        raw = _parse(data, details_name)
        policies = _load(folder / policies_name)
        return DeskView(
            id=shop_id, editable=editable, currency=str(raw.get("currency", "")), timezone=str(raw.get("timezone", "")),
            version=_version(data), details={k: raw[k] for k in DESK_DETAILS if k in raw},
            providers=list(raw.get("providers") or []), services=list(raw.get("services") or []),
            booking=dict(raw.get("booking") or {}), emergency=dict(raw.get("emergency") or {}),
            limits=dict(policies.get("limits") or {}), sites=self._sites(folder),
        )

    def _sites(self, folder: Path) -> list[str]:
        if not (folder / SITES_FILE).is_file():
            return []
        try:
            return check_sites(_load(folder / SITES_FILE))
        except ValueError as exc:
            raise StoreError(f"{SITES_FILE}: {exc}") from None

    def save_sites(self, shop_id: str, sites: Any, *, admin: bool) -> list[str]:
        """Spec 024 FR-006: the websites that may start the shop's calls, set by the admin; the list as saved
        (plain, without doubles). StoreError, with nothing written, otherwise."""
        with self.lock:
            folder, editable = self._find(shop_id)
            if not editable:
                raise StoreError("This is a sample shop: its websites are changed only in the repository.")
            if not admin:
                raise StoreError("Only the admin changes a shop's websites.")
            if not isinstance(sites, list):
                raise StoreError("Send the websites as a list.")
            try:
                checked = check_sites({"allowed_sites": sites})
            except ValueError as exc:
                raise StoreError(str(exc)) from None
            staged = self._staging()
            try:
                (staged / SITES_FILE).write_bytes(_dump({"allowed_sites": checked}))
                _replace(staged / SITES_FILE, folder / SITES_FILE)
            except OSError:
                raise StoreError("The websites could not be saved just now; try again.") from None
            finally:
                shutil.rmtree(staged, ignore_errors=True)
            return checked

    def history(self, shop_id: str) -> list[dict[str, str]]:
        folder, _ = self._find(shop_id)
        prefix = _history_prefix(self._kind(folder))
        names = sorted((p.name for p in (folder / "history").glob(f"{prefix}-*.yaml") if _HISTORY_NAME.fullmatch(p.name)),
                       reverse=True)
        stamps = [(n, n[len(prefix) + 1:]) for n in names]
        return [{"name": n, "saved_at": f"{s[0:4]}-{s[4:6]}-{s[6:8]}T{s[9:11]}:{s[11:13]}:{s[13:15]}Z"} for n, s in stamps]

    # --- making a shop

    def create(self, shop_id: str, name: str, currency: str, zone: str, *, job: str = TALK,
               provider_word: str = "doctor") -> ShopView | DeskView:
        """A new shop with the standard policies and a menu with no items yet (the agent offers it after its first
        save with an item); or, for ``job="front_desk"`` (spec 025), a front desk with the standard front-desk
        policies, emergency line and booking rules, and no providers or services yet."""
        if job not in JOBS:
            raise StoreError(f"There is no such kind of business: {job!r}.")
        word = provider_word.strip().lower() if isinstance(provider_word, str) else ""
        if job == FRONT_DESK and not _PROVIDER_WORD.fullmatch(word):
            raise StoreError("The provider word must be 1 to 30 letters, such as doctor or dentist.")
        if not isinstance(shop_id, str) or not SHOP_ID.fullmatch(shop_id):
            raise StoreError("The shop id must be lowercase letters, digits and underscores, such as corner_cafe.")
        if shop_id in self._sample_folders() or (self.root / shop_id).exists():
            raise StoreError(f"The id {shop_id!r} is already used by another shop.")
        name = (name or "").strip() if isinstance(name, str) else ""
        if not 1 <= len(name) <= MAX_NAME:
            raise StoreError(f"The shop's name must be 1 to {MAX_NAME} characters.")
        if not isinstance(currency, str) or not _CURRENCY.fullmatch(currency):
            raise StoreError("The currency must be 3 capital letters, such as PKR.")
        _check_zone(zone)
        with self.lock:
            if (self.root / shop_id).exists():
                raise StoreError(f"The id {shop_id!r} is already used by another shop.")
            if job == FRONT_DESK:
                self._make_desk(shop_id, name, currency, zone, word)
            else:
                self._make(shop_id, name, currency, zone)
        return self.read(shop_id)

    def _make_desk(self, shop_id: str, name: str, currency: str, zone: str, provider_word: str) -> None:
        standard = _load(self.standard_policies.parent / "front-desk-practice.yaml")
        staged = self._staging()
        try:
            (staged / "vertical.yaml").write_bytes(_dump({
                "id": shop_id, "kind": "clinic", "job": FRONT_DESK, "capabilities": DESK_CAPABILITIES,
                "details": "practice.yaml", "policies": "policies.yaml"}))
            shutil.copyfile(self.standard_policies.parent / "front-desk-policies.yaml", staged / "policies.yaml")
            (staged / "practice.yaml").write_bytes(_dump({
                "id": shop_id, "name": name, "sample": False, "address": "", "phone": "", "timezone": zone,
                "currency": currency, "provider_word": provider_word, "hours": {},
                "emergency": standard["emergency"], "providers": [], "services": [], "booking": standard["booking"]}))
            (staged / "access.yaml").write_bytes(_dump({"owners": []}))
            self.root.mkdir(parents=True, exist_ok=True)
            os.replace(staged, self.root / shop_id)  # the folder appears whole, or not at all
        finally:
            shutil.rmtree(staged, ignore_errors=True)

    def _make(self, shop_id: str, name: str, currency: str, zone: str) -> None:
        staged = self._staging()
        try:
            (staged / "vertical.yaml").write_bytes(_dump({
                "id": shop_id, "kind": "restaurant", "capabilities": ["catalog", "ordering"],
                "catalogue": "menu.yaml", "policies": "policies.yaml"}))
            shutil.copyfile(self.standard_policies, staged / "policies.yaml")
            (staged / "menu.yaml").write_bytes(_dump({
                "id": shop_id, "name": name, "sample": False, "currency": currency, "timezone": zone, "sections": [],
                "fees": {"delivery": 0, "tax": "included"}, "minimum_order": 0, "delivery_minutes": 45,
                "delivery_areas": [], "opening_hours": {"from": "11:00", "to": "23:00"}, "payment": ""}))
            (staged / "access.yaml").write_bytes(_dump({"owners": []}))
            self.root.mkdir(parents=True, exist_ok=True)
            os.replace(staged, self.root / shop_id)  # the folder appears whole, or not at all
        finally:
            shutil.rmtree(staged, ignore_errors=True)

    # --- saving

    def save(self, shop_id: str, edit: dict[str, Any], base_version: str, *, admin: bool) -> str:
        """Saves the shop's details, menu and toppings (and, for the admin, its currency, time zone and limits) after
        the agent's own checks; the new version. StoreError, with nothing written, otherwise."""
        with self.lock:
            return self._save(shop_id, edit, base_version, admin=admin)

    def _save(self, shop_id: str, edit: dict[str, Any], base_version: str, *, admin: bool) -> str:
        folder, editable = self._find(shop_id)
        if not editable:
            raise StoreError("This is a sample shop: it cannot be changed here.")
        if not isinstance(edit, dict):
            raise StoreError("The change could not be read.")
        if self._kind(folder) == FRONT_DESK:
            return self._save_desk(shop_id, folder, edit, base_version, admin=admin)
        current_bytes = (folder / "menu.yaml").read_bytes()
        if base_version != _version(current_bytes):
            raise Stale("The shop was changed since you opened it. Reload it, then make your change again.")
        current = yaml.safe_load(current_bytes.decode("utf-8")) or {}
        policies = _load(folder / "policies.yaml")
        unknown = sorted(set(edit) - {"details", "sections", "toppings", *ADMIN_ONLY})
        if unknown:
            raise StoreError(f"Not a part of a shop: {', '.join(unknown)}.")
        changed_admin_only = [k for k in ("currency", "timezone") if k in edit and edit[k] != current.get(k)]
        limits = policies.get("limits") or {}
        new_limits = {**limits, **edit["limits"]} if isinstance(edit.get("limits"), dict) else limits
        if "limits" in edit and not isinstance(edit["limits"], dict):
            raise StoreError("The limits could not be read.")
        if new_limits != limits:
            changed_admin_only.append("limits")
        if changed_admin_only and not admin:
            raise StoreError(f"Only the admin can change the {' and '.join(w.replace('timezone', 'time zone') for w in changed_admin_only)}.")
        menu = self._menu(shop_id, current, edit)
        new_policies = _dump({**policies, "limits": new_limits}) if new_limits != limits else None
        menu_bytes = _dump(menu)
        self._commit(folder, "menu.yaml", "policies.yaml", menu_bytes, current_bytes, new_policies, "menu",
                     lambda staged: self._check(shop_id, staged))
        return _version(menu_bytes)

    def _save_desk(self, shop_id: str, folder: Path, edit: dict[str, Any], base_version: str, *, admin: bool) -> str:
        """Spec 025: a front desk's save. An owner may change the details, providers, services and booking rules;
        a change to any of DESK_ADMIN_ONLY by an owner is refused, with nothing written (FR-004)."""
        details_name, policies_name = self._files_of(folder)
        current_bytes = (folder / details_name).read_bytes()
        if base_version != _version(current_bytes):
            raise Stale("The business was changed since you opened it. Reload it, then make your change again.")
        current = _parse(current_bytes, details_name)
        policies = _load(folder / policies_name)
        unknown = sorted(set(edit) - {*DESK_PARTS, *DESK_ADMIN_ONLY})
        if unknown:
            raise StoreError(f"Not a part of a front desk: {', '.join(unknown)}.")
        if "limits" in edit and not isinstance(edit["limits"], dict):
            raise StoreError("The limits could not be read.")
        limits = policies.get("limits") or {}
        new_limits = {**limits, **edit["limits"]} if "limits" in edit else limits
        changed = [k for k in ("currency", "timezone", "emergency") if k in edit and edit[k] != current.get(k)]
        if new_limits != limits:
            changed.append("limits")
        if changed and not admin:
            raise StoreError(f"Only the admin can change the {' and '.join(_ADMIN_ONLY_WORDS[k] for k in changed)}.")
        practice_bytes = _dump(self._practice(shop_id, current, edit))
        new_policies = _dump({**policies, "limits": new_limits}) if new_limits != limits else None
        self._commit(folder, details_name, policies_name, practice_bytes, current_bytes, new_policies, "practice",
                     lambda staged: self._check_desk(shop_id, staged))
        return _version(practice_bytes)

    def _practice(self, shop_id: str, current: dict[str, Any], edit: dict[str, Any]) -> dict[str, Any]:
        """The whole practice file after the edit: parts left out keep their current value; ids given are kept,
        the others made from names (FR-007)."""
        details = edit.get("details", {})
        if not isinstance(details, dict):
            raise StoreError("The business's details could not be read.")
        unknown = sorted(set(details) - set(DESK_DETAILS))
        if unknown:
            raise StoreError(f"Not a detail of a front desk: {', '.join(unknown)}.")
        lists: dict[str, list[dict[str, Any]]] = {}
        for part in ("providers", "services"):
            value = edit.get(part, current.get(part) or [])
            if not isinstance(value, list) or not all(isinstance(v, dict) for v in value):
                raise StoreError(f"The {part} could not be read.")
            lists[part] = copy.deepcopy(value)
            _give_ids(lists[part])
        booking = edit.get("booking", current.get("booking") or {})
        if not isinstance(booking, dict):
            raise StoreError("The booking rules could not be read.")
        got = {key: details.get(key, current.get(key)) for key in DESK_DETAILS}
        name = got["name"]
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= MAX_NAME:
            raise StoreError(f"The business's name must be 1 to {MAX_NAME} characters.")
        zone = edit.get("timezone", current.get("timezone"))
        _check_zone(zone)
        word = got["provider_word"].strip().lower() if isinstance(got["provider_word"], str) else ""
        if not _PROVIDER_WORD.fullmatch(word):  # checked on save as on create: it goes into the agent's words (the review)
            raise StoreError("The provider word must be 1 to 30 letters, such as doctor or dentist.")
        practice = {"id": shop_id, "name": name, "sample": False, "address": got["address"], "phone": got["phone"]}
        staff = got["staff_whatsapp"]
        if isinstance(staff, str):
            if staff.strip():  # only spaces is no number (the review)
                practice["staff_whatsapp"] = staff.strip()
        elif staff is not None:
            practice["staff_whatsapp"] = staff  # not text: the practice model refuses it with why
        practice.update({
            "timezone": zone, "currency": edit.get("currency", current.get("currency")),
            "provider_word": word, "hours": got["hours"] if got["hours"] is not None else {},
            "emergency": edit.get("emergency", current.get("emergency")),
            "providers": lists["providers"], "services": lists["services"], "booking": booking,
        })
        missing = missing_parts(practice)
        if missing:
            raise StoreError(f"Add {_listed(missing)} before saving.")
        return practice

    def _commit(self, folder: Path, details_name: str, policies_name: str, new_bytes: bytes, old_bytes: bytes,
                new_policies: bytes | None, prefix: str, check: Callable[[Path], None]) -> None:
        """Stages the folder with the new details file (and policies, when given), checks it as the agent would,
        then replaces the details file first (the part the agent reads), then the policies; if the policies cannot be
        replaced the details go back as they were: all or nothing. The old details go to history only for a save that
        happened."""
        staged = self._staging()
        try:
            shutil.copyfile(folder / "vertical.yaml", staged / "vertical.yaml")
            (staged / policies_name).write_bytes(new_policies if new_policies is not None
                                                 else (folder / policies_name).read_bytes())
            (staged / details_name).write_bytes(new_bytes)
            check(staged)
            try:
                _replace(staged / details_name, folder / details_name)
                if new_policies is not None:
                    try:
                        _replace(staged / policies_name, folder / policies_name)
                    except OSError:
                        (staged / f"{prefix}-before.yaml").write_bytes(old_bytes)
                        _replace(staged / f"{prefix}-before.yaml", folder / details_name)  # back as it was
                        raise
            except OSError:
                raise StoreError("The shop could not be saved just now; try again.") from None
            self._keep(folder, old_bytes, prefix)
        finally:
            shutil.rmtree(staged, ignore_errors=True)

    def restore(self, shop_id: str, name: str, base_version: str, *, admin: bool) -> str:
        """Brings back a menu from the shop's history, as a save (so the menu it replaces is kept too)."""
        with self.lock:
            return self._restore(shop_id, name, base_version, admin=admin)

    def _restore(self, shop_id: str, name: str, base_version: str, *, admin: bool) -> str:
        folder, _ = self._find(shop_id)
        kind = self._kind(folder)
        if (not isinstance(name, str) or not _HISTORY_NAME.fullmatch(name)
                or not name.startswith(f"{_history_prefix(kind)}-") or not (folder / "history" / name).is_file()):
            raise StoreError("There is no such saved version.")
        old = _load(folder / "history" / name)
        if kind == FRONT_DESK:  # spec 025: every part as it was, so an owner's restore of other safety rules is refused
            edit = {"details": {k: old.get(k) for k in DESK_DETAILS}, "providers": old.get("providers") or [],
                    "services": old.get("services") or [], "booking": old.get("booking") or {},
                    "emergency": old.get("emergency"), "currency": old.get("currency"), "timezone": old.get("timezone")}
            return self._save(shop_id, edit, base_version, admin=admin)
        edit = {"details": {k: old[k] for k in DETAILS if k in old}, "sections": old.get("sections") or [],
                "toppings": old.get("toppings") or [], "currency": old.get("currency"), "timezone": old.get("timezone")}
        return self._save(shop_id, edit, base_version, admin=admin)

    # --- inside

    def _staging(self) -> Path:
        staged = self.root / STAGING / secrets.token_hex(8)
        staged.mkdir(parents=True)
        return staged

    def _menu(self, shop_id: str, current: dict[str, Any], edit: dict[str, Any]) -> dict[str, Any]:
        details = edit.get("details", {})
        if not isinstance(details, dict):
            raise StoreError("The shop's details could not be read.")
        unknown = sorted(set(details) - set(DETAILS))
        if unknown:
            raise StoreError(f"Not a detail of a shop: {', '.join(unknown)}.")
        sections = edit.get("sections", current.get("sections") or [])
        toppings = edit.get("toppings", current.get("toppings") or [])
        if not isinstance(sections, list) or not all(isinstance(s, dict) for s in sections):
            raise StoreError("The menu's sections could not be read.")
        if not isinstance(toppings, list) or not all(isinstance(t, dict) for t in toppings):
            raise StoreError("The toppings could not be read.")
        if not sections:
            raise StoreError("The menu needs at least one section with an item.")
        items = [i for s in sections for i in (s.get("items") if isinstance(s.get("items"), list) else [])]
        if not all(isinstance(i, dict) for i in items):
            raise StoreError("The menu's items could not be read.")
        _give_ids([*items, *toppings])
        menu = {"id": shop_id, "name": current.get("name"), "sample": False,
                "currency": edit.get("currency", current.get("currency")),
                "timezone": edit.get("timezone", current.get("timezone")),
                "sections": sections, "toppings": toppings}
        for key in DETAILS:
            menu[key] = details.get(key, current.get(key))
        name = menu.get("name")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= MAX_NAME:
            raise StoreError(f"The shop's name must be 1 to {MAX_NAME} characters.")
        if not menu["toppings"]:
            menu.pop("toppings")
        if isinstance(menu.get("timezone"), str):
            _check_zone(menu["timezone"])
        return menu

    def _check(self, shop_id: str, staged: Path) -> None:
        from order_agent.jobs.talk_to_order.job import TalkToOrderJob  # the agent's own start check

        try:
            TalkToOrderJob(load_vertical(staged), _NoCart())
        except (VerticalError, ValueError) as exc:
            raise StoreError(str(exc).replace(f"{staged.name}/", "").replace(staged.name, shop_id)) from None

    def _check_desk(self, shop_id: str, staged: Path) -> None:
        """Spec 025: the front desk's own start check, with stand-in connectors (a check sends nothing)."""
        from order_agent.jobs.capabilities.connectors import DeskConnectors, MemoryCalendar, NoMessenger
        from order_agent.jobs.front_desk.job import FrontDeskJob

        try:
            FrontDeskJob(load_business(staged), DeskConnectors(MemoryCalendar(), NoMessenger(), None))
        except ValueError as exc:
            raise StoreError(str(exc).replace(f"{staged.name}/", "").replace(staged.name, shop_id)) from None

    def _keep(self, folder: Path, old_bytes: bytes, prefix: str = "menu") -> None:
        """The details file before this save (the menu, or a front desk's practice), in history/; only the last
        HISTORY_KEPT of that kind are kept."""
        history = folder / "history"
        history.mkdir(exist_ok=True)
        stamp = self.clock().astimezone(timezone.utc).strftime("%Y%m%dT%H%M%S%f") + "Z"
        path, n = history / f"{prefix}-{stamp}.yaml", 1
        while path.exists():
            n += 1
            path = history / f"{prefix}-{stamp}-{n}.yaml"
        path.write_bytes(old_bytes)
        kept = sorted((p for p in history.glob(f"{prefix}-*.yaml") if _HISTORY_NAME.fullmatch(p.name)), key=lambda p: p.name)
        for old in kept[:-HISTORY_KEPT]:
            old.unlink(missing_ok=True)


def _history_prefix(job: str) -> str:
    return "practice" if job == FRONT_DESK else "menu"


def _listed(parts: list[str]) -> str:
    """'a, b and c'."""
    return parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"


def _check_zone(zone: Any) -> None:
    try:
        ZoneInfo(zone)
    except (ZoneInfoNotFoundError, ValueError, TypeError, OSError):  # OSError: a name no file can have (the review)
        raise StoreError(f"Unknown time zone {zone!r}; use a name such as Asia/Karachi.") from None


def _give_ids(entries: list[dict[str, Any]]) -> None:
    """Keeps every id given (checked against the id rule); gives the others one made from their name, unused in the
    shop: "green-tea", then "green-tea-2" (FR-007)."""
    used: set[str] = set()
    for entry in entries:
        given = entry.get("id")
        if given not in (None, ""):
            if not isinstance(given, str) or not _ITEM_ID.fullmatch(given):
                raise StoreError(f"The id {given!r} must be lowercase letters and digits joined by '-', such as green-tea.")
            used.add(given)
    for entry in entries:
        if entry.get("id") in (None, ""):
            base = slug(str(entry.get("name") or ""))
            candidate, n = base, 1
            while candidate in used:
                n += 1
                candidate = f"{base}-{n}"
            entry["id"] = candidate
            used.add(candidate)
