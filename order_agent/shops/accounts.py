"""Sign-ins for the admin panel (spec 021, FR-004, FR-005): the admin from the server's settings, the owners of each shop
in that shop's ``access.yaml`` as scrypt hashes only. Five wrong passwords pause a user name, from one address, for 15 minutes.

No password, hash or stamp is ever logged or returned to a page; a wrong sign-in says nothing about which part was
wrong.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import yaml

from loguru import logger

from order_agent.shops.store import SHOP_ID, STAGING, ShopStore, _replace

USER = re.compile(r"^[A-Za-z0-9._-]+$")
USER_LENGTH = (3, 40)
MIN_PASSWORD = 12
ONE_TIME_BYTES = 12  # 16 characters once encoded
MISSES = 5
PAUSE_SECS = 15 * 60
_N, _R, _P, _KEY = 2**14, 8, 1, 64


@dataclass(frozen=True)
class Identity:
    user: str
    role: str  # "admin" or "owner"
    shop: str | None  # the one shop an owner may see; None for the admin
    stamp: str  # from the password: a changed password ends every older session


class AccountError(ValueError):
    """A sign-in or an account change that cannot be done, in plain words."""


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def hash_password(text: str) -> str:
    salt = secrets.token_bytes(16)
    key = hashlib.scrypt(text.encode("utf-8"), salt=salt, n=_N, r=_R, p=_P, dklen=_KEY)
    return f"scrypt${_N}${_R}${_P}${_b64(salt)}${_b64(key)}"


def password_ok(text: str, stored: str) -> bool:
    try:
        kind, n, r, p, salt, key = stored.split("$")
        if kind != "scrypt":
            return False
        expected = base64.b64decode(key)
        found = hashlib.scrypt(text.encode("utf-8"), salt=base64.b64decode(salt), n=int(n), r=int(r), p=int(p),
                               dklen=len(expected))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(found, expected)


_DUMMY = hash_password(secrets.token_hex(16))  # checked against for an unknown user name, so both take as long


def _stamp(key: bytes, material: str) -> str:
    """An HMAC under the server's key: a session can be read by its holder, so its stamp must tell nothing about a
    password (the review: a plain SHA-256 of the admin password could be guessed offline)."""
    return hmac.new(key, material.encode("utf-8"), hashlib.sha256).hexdigest()[:16]


class Lockout:
    """Five misses for one user name from one client pause that pair for 15 minutes, in this process (data-model.md
    Lockout). Per client, so a stranger's guesses cannot lock the real admin out (the review)."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.clock = clock
        self._misses: dict[str, list[float]] = {}
        self._paused: dict[str, float] = {}
        self._lock = threading.Lock()  # sign-ins run in threads

    def check(self, user: str, client: str = "-") -> None:
        key = f"{user.lower()}|{client}"
        with self._lock:
            until = self._paused.get(key)
            if until is not None:
                if self.clock() < until:
                    raise AccountError("Too many wrong passwords: this sign-in is paused for 15 minutes.")
                self._paused.pop(key, None)

    def miss(self, user: str, client: str = "-") -> None:
        key, now = f"{user.lower()}|{client}", self.clock()
        with self._lock:
            recent = [t for t in self._misses.get(key, []) if now - t < PAUSE_SECS] + [now]
            self._misses[key] = recent
            if len(recent) >= MISSES:
                self._paused[key] = now + PAUSE_SECS
                self._misses.pop(key, None)

    def clear(self, user: str, client: str = "-") -> None:
        with self._lock:
            self._misses.pop(f"{user.lower()}|{client}", None)


class Accounts:
    def __init__(self, store: ShopStore, admin_user: str | None, admin_password: str | None,
                 lockout: Lockout | None = None, *, stamp_key: str) -> None:
        """``stamp_key``: the server's session secret, so stamps cannot be computed without it. Required: a random
        key would end every session at each restart."""
        if admin_password is not None and len(admin_password) < MIN_PASSWORD:
            raise ValueError(f"ORDER_AGENT_ADMIN_PASSWORD must have at least {MIN_PASSWORD} characters")
        self.store = store
        self.admin_user = admin_user if admin_user and admin_password else None
        self._admin_password = admin_password if self.admin_user else None
        self.lockout = lockout or Lockout()
        if not stamp_key:
            raise ValueError("a stamp key is needed: the session secret")
        self._key = stamp_key.encode("utf-8")
        self._warned: set[str] = set()  # broken owners files already logged: once each, not on every request

    # --- the owners' file

    def _access_path(self, shop_id: str) -> Path:
        folder = self.store._folder(shop_id)
        if folder is None:
            raise AccountError("There is no such shop.")
        return folder / "access.yaml"

    def _read(self, shop_id: str) -> list[dict[str, str]]:
        return _owners_in(self._access_path(shop_id))

    def _write(self, shop_id: str, owners: list[dict[str, str]]) -> None:
        path = self._access_path(shop_id)
        temp = path.with_name(f".access-{secrets.token_hex(4)}.yaml")
        temp.write_text(yaml.safe_dump({"owners": owners}, sort_keys=False), encoding="utf-8")
        try:
            _replace(temp, path)  # retried: on Windows a sign-in reading the file blocks it for a moment
        except OSError:
            temp.unlink(missing_ok=True)
            raise AccountError("The sign-ins could not be saved just now; try again.") from None

    def _all_owners(self) -> dict[str, tuple[str, dict[str, str]]]:
        """Every owner by lowercased user name: (shop, record). Reads only the access files, each on its own: one
        that cannot be read is skipped and logged, and locks no one else out (the review)."""
        found: dict[str, tuple[str, dict[str, str]]] = {}
        root = self.store.root
        folders = sorted(p for p in root.iterdir() if p.is_dir() and p.name != STAGING) if root.is_dir() else []
        for folder in folders:
            if not SHOP_ID.fullmatch(folder.name) or not (folder / "vertical.yaml").is_file():
                continue
            try:
                owners = _owners_in(folder / "access.yaml")
            except AccountError as exc:
                message = f"Admin panel: the owners of {folder.name!r} are skipped: {exc}"
                if message not in self._warned:
                    self._warned.add(message)
                    logger.warning(message)
                continue
            for owner in owners:
                found.setdefault(owner["user"].lower(), (folder.name, owner))
        return found

    def owners(self, shop_id: str) -> list[str]:
        return [o["user"] for o in self._read(shop_id)]

    # --- the admin's changes

    def add_owner(self, shop_id: str, user: str) -> str:
        """Adds an owner's sign-in to a shop; its one-time password, which is shown once and never stored."""
        if not isinstance(user, str) or not USER_LENGTH[0] <= len(user) <= USER_LENGTH[1]:
            raise AccountError(f"A user name must be {USER_LENGTH[0]} to {USER_LENGTH[1]} characters.")
        if not USER.fullmatch(user):
            raise AccountError("A user name may hold only letters, digits, '.', '_' and '-'.")
        if self.admin_user and user.lower() == self.admin_user.lower():
            raise AccountError(f"The user name {user!r} is already used.")
        one_time = secrets.token_urlsafe(ONE_TIME_BYTES)
        hashed = hash_password(one_time)  # slow: outside the lock
        with self.store.lock:  # the check and the write together, so two adds at once cannot both take a name
            if user.lower() in self._all_owners():
                raise AccountError(f"The user name {user!r} is already used.")
            self._write(shop_id, [*self._read(shop_id), {"user": user, "hash": hashed}])
        return one_time

    def remove_owner(self, shop_id: str, user: str) -> None:
        with self.store.lock:
            owners = self._read(shop_id)
            kept = [o for o in owners if o["user"].lower() != str(user).lower()]
            if len(kept) == len(owners):
                raise AccountError("There is no such owner.")
            self._write(shop_id, kept)

    # --- signing in

    def check(self, user: str, password: str, client: str = "-") -> Identity | None:
        """Who signs in, or None (the same None, taking as long, for an unknown user, the admin's name and a wrong
        password). AccountError while this user name is paused for this client."""
        if not isinstance(user, str) or not isinstance(password, str) or not user:
            return None
        self.lockout.check(user, client)
        if self.admin_user is not None and user.lower() == self.admin_user.lower():
            password_ok(password, _DUMMY)  # as long as an owner's check: the admin's name does not show (the review)
            if hmac.compare_digest(password.encode("utf-8"), self._admin_password.encode("utf-8")):
                self.lockout.clear(user, client)
                return Identity(self.admin_user, "admin", None, self._admin_stamp())
            self.lockout.miss(user, client)
            return None
        found = self._all_owners().get(user.lower())
        if found is None:
            password_ok(password, _DUMMY)  # as long as a real check
            self.lockout.miss(user, client)
            return None
        shop_id, owner = found
        if not password_ok(password, owner["hash"]):
            self.lockout.miss(user, client)
            return None
        self.lockout.clear(user, client)
        return Identity(owner["user"], "owner", shop_id, _stamp(self._key, "owner:" + owner["hash"]))

    def _admin_stamp(self) -> str:
        return _stamp(self._key, "admin:" + (self._admin_password or ""))

    def current_stamp(self, user: str) -> str | None:
        """The stamp a session of this user must carry now; None when the user is gone."""
        if self.admin_user is not None and user.lower() == self.admin_user.lower():
            return self._admin_stamp()
        found = self._all_owners().get(user.lower())
        return _stamp(self._key, "owner:" + found[1]["hash"]) if found else None

    def change_password(self, user: str, current: str, new: str) -> None:
        if not isinstance(new, str) or len(new) < MIN_PASSWORD:
            raise AccountError(f"A new password must have at least {MIN_PASSWORD} characters.")
        found = self._all_owners().get(str(user).lower())
        if found is None or not password_ok(current if isinstance(current, str) else "", found[1]["hash"]):
            raise AccountError("The current password is not right.")
        shop_id, old = found
        hashed = hash_password(new)  # slow: outside the lock
        with self.store.lock:
            now = self._all_owners().get(str(user).lower())
            if now is None or now[1]["hash"] != old["hash"]:  # removed, or changed meanwhile
                raise AccountError("The current password is not right.")
            owners = [{**o, "hash": hashed} if o["user"].lower() == user.lower() else o for o in self._read(shop_id)]
            self._write(shop_id, owners)


def _owners_in(path: Path) -> list[dict[str, str]]:
    """The owners in one access file; AccountError when it cannot be read (not UTF-8, not YAML, not a mapping)."""
    if not path.is_file():
        return []
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        raise AccountError(f"{path.parent.name}/access.yaml cannot be read ({type(exc).__name__})") from None
    owners = data.get("owners") if isinstance(data, dict) else None
    if not isinstance(owners, list):
        return []
    return [o for o in owners if isinstance(o, dict) and isinstance(o.get("user"), str) and isinstance(o.get("hash"), str)]
