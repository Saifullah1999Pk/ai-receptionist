"""The admin panel on the web app (spec 021, contracts/admin-api.md): one page at /admin and its API under /api/admin.

The storage, sign-ins and sessions are ``order_agent.shops``; this module only speaks HTTP. Every answer is
``no-store``. Every POST or DELETE must be JSON from our own address (the check the call API uses), so a page on
another site cannot act for a signed-in user; the session cookie is HttpOnly and SameSite=Strict, and Secure when the
request came over HTTPS. An owner's session names one shop: every other shop is "not found" to them.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from dataclasses import asdict
from http.cookies import SimpleCookie
from pathlib import Path
from typing import Any

from loguru import logger

from order_agent.config import Settings
from order_agent.shops.accounts import AccountError, Accounts, Identity
from order_agent.shops.sessions import SESSION_HOURS, Sessions
from order_agent.shops.store import TALK, DeskView, ShopStore, Stale, StoreError

SESSION_COOKIE = "ra_admin"
SIGN_INS_AT_ONCE = 2  # each checks a password slowly on purpose, in a thread
SIGN_INS_WAITING = 12  # running or waiting; more are answered 429 at once (the re-review)
SIGN_INS_PER_ADDRESS = 2  # in hand from one address, so one address cannot fill the queue and turn the admin away
PAGE_DIR = Path(__file__).parent / "page" / "admin"
_FILES = {"admin.js": "text/javascript; charset=utf-8", "admin.css": "text/css; charset=utf-8"}
MAX_BODY = 256 * 1024  # a whole menu; far above any real one
WRONG_SIGN_IN = "The user name or the password is not right."


class _Answer(Exception):
    def __init__(self, status: int, error: str, message: str) -> None:
        super().__init__(message)
        self.status, self.error, self.message = status, error, message


class AdminPanel:
    """What the endpoints share, built on first use from the settings (so a web app without them still starts)."""

    def __init__(self, settings: Callable[[], Settings], samples: Path = Path("verticals"),
                 standard_policies: Path = Path("standard") / "policies.yaml") -> None:
        self._settings = settings
        self.samples = Path(samples)
        self.standard_policies = Path(standard_policies)
        self._parts: tuple[ShopStore, Accounts, Sessions] | None = None
        # Sign-ins hash slowly on purpose: at most two at once, in threads, so they never hold up calls (the review)
        self.sign_ins = asyncio.Semaphore(SIGN_INS_AT_ONCE)
        self.sign_ins_waiting = 0  # beyond SIGN_INS_WAITING a sign-in is told at once to try later, not queued
        self.sign_ins_from: dict[str, int] = {}  # in hand per address (the event loop only: no lock needed)

    def settings(self) -> Settings:
        return self._settings()

    def parts(self) -> tuple[ShopStore, Accounts, Sessions]:
        if self._parts is None:
            s = self._settings()
            if not (s.admin_user and s.admin_password and s.session_secret):
                raise _Answer(503, "not_set_up", "The admin panel is not set up on this server.")
            try:
                store = ShopStore(s.shops_dir, self.samples, self.standard_policies)
                accounts = Accounts(store, s.admin_user, s.admin_password, stamp_key=s.session_secret)
                self._parts = (store, accounts, Sessions(s.session_secret))
            except ValueError as exc:  # a setting too short: the message names the setting, never its value
                logger.error(f"The admin panel is not set up: {exc}")
                raise _Answer(503, "not_set_up", "The admin panel is not set up on this server.") from None
        return self._parts


# --- HTTP pieces


def _header(scope, name: bytes) -> bytes | None:
    for key, value in scope.get("headers", []):
        if key == name:
            return value
    return None


async def _respond(send, status: int, content_type: str, body: bytes, extra: list | None = None,
                   cache: bytes = b"no-store") -> None:
    await send({"type": "http.response.start", "status": status, "headers": [
        (b"content-type", content_type.encode("ascii")), (b"content-length", str(len(body)).encode("ascii")),
        (b"cache-control", cache), (b"x-content-type-options", b"nosniff"), (b"referrer-policy", b"same-origin"),
        (b"x-frame-options", b"DENY"), *(extra or [])]})
    await send({"type": "http.response.body", "body": body})


async def _json(send, status: int, data: Any, extra: list | None = None) -> None:
    await _respond(send, status, "application/json", json.dumps(data).encode("utf-8"), extra)


async def _read(receive) -> bytes | None:
    chunks, size = [], 0
    while True:
        message = await receive()
        if message["type"] != "http.request":
            break
        chunk = message.get("body", b"")
        size += len(chunk)
        if size > MAX_BODY:
            return None
        chunks.append(chunk)
        if not message.get("more_body", False):
            break
    return b"".join(chunks)


def _from_another_site(scope) -> bool:
    origin = _header(scope, b"origin")
    return origin is not None and origin.partition(b"://")[2].lower() != (_header(scope, b"host") or b"").lower()


def client_address(scope) -> str:
    """Who asks, for the sign-in pause and the call-start limit (spec 024): behind our own proxy (a request from this machine) the last address the proxy
    added to X-Forwarded-For, which a client cannot forge; else the address that connected."""
    peer = (scope.get("client") or ("-", 0))[0] or "-"
    lines = [v for k, v in scope.get("headers", []) if k.lower() == b"x-forwarded-for"]
    forwarded = lines[-1] if lines else None  # the proxy adds its hop to the last line (the review of 2027-01-02)
    if peer in ("127.0.0.1", "::1") and forwarded:
        return forwarded.decode("latin-1").split(",")[-1].strip() or peer
    return peer


def _https(scope) -> bool:
    return scope.get("scheme") == "https" or (_header(scope, b"x-forwarded-proto") or b"").lower() == b"https"


def _cookie(scope, value: str, max_age: int) -> tuple[bytes, bytes]:
    parts = [f"{SESSION_COOKIE}={value}", "Path=/", "HttpOnly", "SameSite=Strict", f"Max-Age={max_age}"]
    if _https(scope):
        parts.append("Secure")
    return b"set-cookie", "; ".join(parts).encode("ascii")


def _token(scope) -> str | None:
    raw = _header(scope, b"cookie")
    if raw is None:
        return None
    jar: SimpleCookie = SimpleCookie()
    try:
        jar.load(raw.decode("latin-1"))
    except Exception:  # noqa: BLE001 - a broken cookie header is no session
        return None
    morsel = jar.get(SESSION_COOKIE)
    return morsel.value if morsel else None


# --- the endpoints


Handler = Callable[["_Request"], tuple[int, Any, list]]  # run in a worker thread: the store and hashing block


class _Request:
    def __init__(self, panel: AdminPanel, scope, body: Any) -> None:
        self.panel, self.scope, self.body = panel, scope, body
        self.params: dict[str, str] = scope.get("path_params", {})
        self.who: Identity | None = None

    def field(self, name: str) -> Any:
        return self.body.get(name) if isinstance(self.body, dict) else None


class AdminEndpoint:
    """One path of the API: its methods, whether it needs a session (and the admin), and the handler. ``slow``: it
    checks a password, so it is held to the sign-in limits; nothing else is (signing out never waits)."""

    def __init__(self, panel: AdminPanel, handlers: dict[str, Handler], *, signed_in: bool = True,
                 admin: bool = False, slow: bool = False) -> None:
        self.panel, self.handlers, self.signed_in, self.admin = panel, handlers, signed_in, admin
        self.slow = slow

    async def __call__(self, scope, receive, send) -> None:
        method = scope.get("method", "GET")
        handler = self.handlers.get(method)
        if handler is None:
            await _respond(send, 405, "text/plain; charset=utf-8", b"Method not allowed",
                           [(b"allow", ", ".join(self.handlers).encode("ascii"))])
            return
        try:
            _, accounts, sessions = self.panel.parts()
            body: Any = None
            if _from_another_site(scope):  # GET too: the runner's CORS lets any site read with the cookie (the review)
                raise _Answer(403, "forbidden", "This page may not do that.")
            if method in ("POST", "DELETE"):
                if method == "POST":
                    kind = (_header(scope, b"content-type") or b"").split(b";")[0].strip().lower()
                    if kind != b"application/json":
                        raise _Answer(415, "bad_request", "Send JSON.")
                    raw = await _read(receive)
                    if raw is None:
                        raise _Answer(413, "bad_request", "That is too large.")
                    try:
                        body = json.loads(raw or b"{}")
                    except (ValueError, RecursionError):
                        raise _Answer(400, "bad_request", "That could not be read.") from None
            request = _Request(self.panel, scope, body)
            if not self.slow:
                status, data, extra = await asyncio.to_thread(self._run, handler, request, accounts, sessions)
            else:
                panel, who = self.panel, client_address(scope)
                if panel.sign_ins_waiting >= SIGN_INS_WAITING or panel.sign_ins_from.get(who, 0) >= SIGN_INS_PER_ADDRESS:
                    raise _Answer(429, "busy", "Too many sign-ins just now: try again in a minute.")
                panel.sign_ins_waiting += 1
                panel.sign_ins_from[who] = panel.sign_ins_from.get(who, 0) + 1
                try:
                    async with panel.sign_ins:
                        status, data, extra = await asyncio.to_thread(self._run, handler, request, accounts, sessions)
                finally:
                    panel.sign_ins_waiting -= 1
                    panel.sign_ins_from[who] -= 1
                    if not panel.sign_ins_from[who]:
                        del panel.sign_ins_from[who]
        except _Answer as answer:
            await _json(send, answer.status, {"error": answer.error, "message": answer.message})
            return
        except Stale as stale:
            await _json(send, 409, {"error": "stale", "message": str(stale)})
            return
        except (StoreError, AccountError) as refused:
            await _json(send, 422, {"error": "refused", "message": str(refused)})
            return
        await _json(send, status, data, extra)

    def _run(self, handler: Handler, request: "_Request", accounts: Accounts, sessions: Sessions):
        if self.signed_in:
            who = sessions.read(_token(request.scope))
            if who is None or accounts.current_stamp(who.user) != who.stamp:
                raise _Answer(401, "signed_out", "Please sign in.")
            if self.admin and who.role != "admin":
                raise _Answer(403, "forbidden", "Only the admin can do that.")
            request.who = who
        return handler(request)


def _shop_for(request: _Request) -> str:
    """The shop in the path, when this session may see it (an owner: only their own; else "not found")."""
    shop_id = request.params.get("shop_id", "")
    who = request.who
    if who is None or (who.role == "owner" and who.shop != shop_id):
        raise _Answer(404, "not_found", "There is no such shop.")
    return shop_id


def _login(request: _Request):
    _, accounts, sessions = request.panel.parts()
    user, password = request.field("user"), request.field("password")
    try:
        who = (accounts.check(user, password, client=client_address(request.scope))
               if isinstance(user, str) and isinstance(password, str) else None)
    except AccountError as paused:
        raise _Answer(429, "paused", str(paused)) from None
    if who is None:
        raise _Answer(401, "wrong", WRONG_SIGN_IN)
    cookie = _cookie(request.scope, sessions.issue(who), SESSION_HOURS * 3600)
    return 200, {"user": who.user, "role": who.role, "shop": who.shop}, [cookie]


def _logout(request: _Request):
    return 200, {"ok": True}, [_cookie(request.scope, "", 0)]


def _me(request: _Request):
    who = request.who
    return 200, {"user": who.user, "role": who.role, "shop": who.shop}, []


def _shops(request: _Request):
    store, _, _ = request.panel.parts()
    entries = store.entries()
    if request.who.role == "owner":
        entries = [e for e in entries if e.id == request.who.shop and e.editable]
    return 200, [asdict(e) for e in entries], []


def _create(request: _Request):
    if request.who.role != "admin":
        raise _Answer(403, "forbidden", "Only the admin can do that.")
    store, _, _ = request.panel.parts()
    job, word = request.field("job"), request.field("provider_word")
    view = store.create(request.field("id"), request.field("name"), request.field("currency"), request.field("timezone"),
                        job=TALK if job is None else job, provider_word="doctor" if word is None else word)
    logger.info(f"Admin panel: {request.who.user} made the shop {view.id!r}")
    return 201, asdict(view), []


def _read_shop(request: _Request):
    store, _, _ = request.panel.parts()
    shop_id = _shop_for(request)
    try:
        view = store.read(shop_id)
    except StoreError:
        raise _Answer(404, "not_found", "There is no such shop.") from None
    if request.who.role == "owner" and not view.editable:
        raise _Answer(404, "not_found", "There is no such shop.")
    data = asdict(view)
    if isinstance(view, DeskView):  # spec 025 FR-012: where its bookings go, with no calendar id or key shown
        settings = request.panel.settings()
        data["calendar"] = "google" if settings.calendars.get(shop_id) and settings.google_key_file else "file"
    return 200, data, []


def _save_shop(request: _Request):
    store, _, _ = request.panel.parts()
    shop_id = _shop_for(request)
    if store._folder(shop_id) is None and request.who.role == "owner":
        raise _Answer(404, "not_found", "There is no such shop.")
    edit, version = request.field("edit"), request.field("version")
    if not isinstance(edit, dict) or not isinstance(version, str):
        raise _Answer(400, "bad_request", "Send the change and the version it started from.")
    new = store.save(shop_id, edit, version, admin=request.who.role == "admin")
    logger.info(f"Admin panel: {request.who.user} saved the shop {shop_id!r}")
    return 200, {"version": new}, []


def _history(request: _Request):
    store, _, _ = request.panel.parts()
    return 200, store.history(_shop_for(request)), []


def _restore(request: _Request):
    store, _, _ = request.panel.parts()
    shop_id = _shop_for(request)
    name, version = request.field("name"), request.field("version")
    new = store.restore(shop_id, name if isinstance(name, str) else "", version if isinstance(version, str) else "",
                        admin=request.who.role == "admin")
    logger.info(f"Admin panel: {request.who.user} brought back {name!r} of the shop {shop_id!r}")
    return 200, {"version": new}, []


def _save_sites(request: _Request):
    """Spec 024: the admin sets the websites that may start the shop's calls."""
    store, _, _ = request.panel.parts()
    shop_id = _shop_for(request)
    saved = store.save_sites(shop_id, request.field("sites"), admin=request.who.role == "admin")
    logger.info(f"Admin panel: {request.who.user} set the websites of the shop {shop_id!r}: {', '.join(saved) or 'none'}")
    return 200, {"sites": saved}, []


def _owners(request: _Request):
    _, accounts, _ = request.panel.parts()
    return 200, accounts.owners(request.params.get("shop_id", "")), []


def _add_owner(request: _Request):
    _, accounts, _ = request.panel.parts()
    shop_id = request.params.get("shop_id", "")
    user = request.field("user")
    one_time = accounts.add_owner(shop_id, user if isinstance(user, str) else "")
    logger.info(f"Admin panel: {request.who.user} added the owner {user!r} to {shop_id!r}")
    return 201, {"user": user, "password": one_time}, []  # shown once; never stored or logged


def _remove_owner(request: _Request):
    _, accounts, _ = request.panel.parts()
    accounts.remove_owner(request.params.get("shop_id", ""), request.params.get("user", ""))
    return 200, {"ok": True}, []


def _password(request: _Request):
    _, accounts, sessions = request.panel.parts()
    who = request.who
    if who.role != "owner":
        raise _Answer(403, "forbidden", "The admin's password is set on the server.")
    current, new = request.field("current"), request.field("new")
    accounts.change_password(who.user, current if isinstance(current, str) else "", new if isinstance(new, str) else "")
    fresh = accounts.check(who.user, new, client=client_address(request.scope))
    cookie = _cookie(request.scope, sessions.issue(fresh), SESSION_HOURS * 3600)
    return 200, {"ok": True}, [cookie]


class AdminPage:
    """GET /admin: the page; GET /admin-files/{name}: only its listed files."""

    def __init__(self, name: str | None = None) -> None:
        self.name = name

    async def __call__(self, scope, receive, send) -> None:
        name = self.name or scope.get("path_params", {}).get("name", "")
        if self.name is None and name not in _FILES:
            await _respond(send, 404, "text/plain; charset=utf-8", b"Not found")
            return
        path = PAGE_DIR / (name if self.name is None else "index.html")
        kind = _FILES.get(name, "text/html; charset=utf-8")
        await _respond(send, 200, kind, path.read_bytes(), cache=b"no-cache")


def register_admin(app, panel: AdminPanel) -> None:
    add = app.router.add_route
    add("/admin", AdminPage("index.html"), methods=["GET"], include_in_schema=False)
    add("/admin-files/{name}", AdminPage(), methods=["GET"], include_in_schema=False)
    routes: list[tuple[str, AdminEndpoint]] = [
        ("/api/admin/login", AdminEndpoint(panel, {"POST": _login}, signed_in=False, slow=True)),
        ("/api/admin/logout", AdminEndpoint(panel, {"POST": _logout}, signed_in=False)),
        ("/api/admin/me", AdminEndpoint(panel, {"GET": _me})),
        ("/api/admin/password", AdminEndpoint(panel, {"POST": _password})),
        ("/api/admin/shops", AdminEndpoint(panel, {"GET": _shops, "POST": _create})),
        ("/api/admin/shops/{shop_id}", AdminEndpoint(panel, {"GET": _read_shop, "POST": _save_shop})),
        ("/api/admin/shops/{shop_id}/history", AdminEndpoint(panel, {"GET": _history})),
        ("/api/admin/shops/{shop_id}/restore", AdminEndpoint(panel, {"POST": _restore})),
        ("/api/admin/shops/{shop_id}/sites", AdminEndpoint(panel, {"POST": _save_sites}, admin=True)),
        ("/api/admin/shops/{shop_id}/owners", AdminEndpoint(panel, {"GET": _owners, "POST": _add_owner}, admin=True)),
        ("/api/admin/shops/{shop_id}/owners/{user}", AdminEndpoint(panel, {"DELETE": _remove_owner}, admin=True)),
    ]
    for path, endpoint in routes:
        add(path, endpoint, methods=list(endpoint.handlers), include_in_schema=False)

