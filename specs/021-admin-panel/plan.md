# Implementation Plan: An admin panel for shops and their menus

**Architecture:** a new `order_agent/shops/` package holds the shops folder (`store.py`), sign-ins (`accounts.py`)
and sessions (`sessions.py`); it knows nothing about the web. The web side is `order_agent/heads/livekit/admin.py`
(plain ASGI endpoints in the style of `web.py`, registered by `register_livekit`) and one page,
`order_agent/heads/livekit/page/admin/` (HTML, CSS and a plain script, no build step, like the shop page). The job
registry reads the repository's samples (`verticals/`, strict as today) and the shops folder (each package on its own:
one that fails is skipped and reported). The agent is unchanged: it already reads shops through the registry on every
call.
**Spec:** `specs/021-admin-panel/spec.md`; design: `docs/superpowers/specs/2027-01-01-admin-panel-design.md`.
**Constitution check:** passes. I (headless MVC): storage and sign-in are plain Python with no web import; the web is
a head. II: nothing changes how the agent decides. III: every part starts with a failing test; unit tests use temporary
folders and no network. IV: SC-001 is checked with a recorded text-mode order. V: no new service, no paid tool; the
password and session secret live only in `.env`.

## Technical Context

Python 3.12, the existing FastAPI app (raw ASGI endpoints), pydantic models in `order_agent/model/vertical.py`,
PyYAML, standard library `hashlib.scrypt`, `hmac`, `secrets`. Plain browser JavaScript; its small pure functions are
checked with node, as `tests/js/shop_check.mjs` checks the shop page. No new dependency.

## Files and interfaces

| File | Holds |
| --- | --- |
| `order_agent/shops/store.py` | `ShopStore(root, samples)`: `entries()` (every shop: id, name, editable, error), `read(id) -> ShopView` (details, sections, toppings, version), `create(id, name, currency, timezone)`, `save(id, edit, base_version) -> version`, `history(id)`, `restore(id, version_name, base_version)`; `StoreError` with a plain message. A save builds the package in a temporary folder, runs `load_vertical` and `TalkToOrderJob` on it, then replaces the menu file with `os.replace`; a new shop is a temporary folder renamed into place. |
| `order_agent/shops/accounts.py` | `hash_password(text) -> str`, `password_ok(text, stored) -> bool` (scrypt, n=2**14, r=8, p=1, 16-byte salt; constant-time compare); `Accounts(store)`: `owners(id)`, `add_owner(id, user) -> one-time password`, `remove_owner(id, user)`, `change_password(...)`, `check(user, password) -> Identity or None` (admin from settings, owners from the shops); `Lockout`: five misses pause a user name for 15 minutes. |
| `order_agent/shops/sessions.py` | `Sessions(secret)`: `issue(identity) -> token`, `read(token) -> Identity or None`; HMAC-SHA256 over a small JSON (user, role, shop, expiry, password stamp); 12 hours. |
| `order_agent/jobs/registry.py` | `JobRegistry(..., shops_dir=None)`: talk to order offers samples and shops; a broken shop in the shops folder is skipped, with its reason logged and kept for the admin. |
| `order_agent/config.py` | `shops_dir`, `admin_user`, `admin_password`, `session_secret` (`ORDER_AGENT_SHOPS_DIR`, `ORDER_AGENT_ADMIN_USER`, `ORDER_AGENT_ADMIN_PASSWORD`, `ORDER_AGENT_SESSION_SECRET`). |
| `order_agent/heads/livekit/admin.py` | The endpoints in [contracts/admin-api.md](contracts/admin-api.md). |
| `order_agent/heads/livekit/page/admin/` | `index.html`, `admin.css`, `admin.js` (sign in, the shop list, the shop editor, history, owners). |
| `shops/` | git-ignored. |
| `standard/policies.yaml` | the standard policies a new shop gets (today's pizza policies, copied). |
| `tests/test_shop_store.py`, `tests/test_admin_accounts.py`, `tests/test_admin_sessions.py`, `tests/test_admin_web.py`, `tests/test_admin_page_js.py` + `tests/js/admin_check.mjs` | the tests. |
| `README.md`, `docs/admin-panel.md` | how to set it up, the settings, the deploy step for the proxy. |

## Review focus

1. No path from the web to another shop's files: ids are checked before any path is built; an owner's session names
   one shop and every endpoint checks it.
2. A save that fails a check leaves the files byte for byte as they were; a crash mid-save leaves the old files.
3. No password, hash, secret or session token in a response, a log line or an error.
4. The registry: a broken shop never raises out of it; the samples stay strict.
5. The page puts every server or user text on the page as text, never as HTML.
