# Implementation Plan: The talk-to-order widget on other websites

**Branch**: `024-widget-other-sites` (from `main` 1c38cb2) | **Date**: 2027-01-02 | **Spec**: [spec.md](spec.md)

**Architecture:** the list is a shop file read with the rest of the shop; the web head checks it on the one request
that may come from another website (starting a talk-to-order call), answers the browser's preflight, and counts call
starts per address. No new layer and no new dependency.

**Constitution check:** passes. I: the list and its rules are `model/`; the store writes it; the heads only check and
answer. II: the LLM is not involved. III: tests first; browser behaviour tested through the headers and a jsdom
check. IV: SC-001 is checked automatically. V: free; no secret in any page.

## Design

- **The list** (`order_agent/model/sites.py`): `Sites` (strict, `allowed_sites: tuple[str, ...]`, at most 20), each
  an origin made plain (`canonical_origin`: lower case, no trailing slash; `https://host[:port]`, or `http://localhost`
  / `http://127.0.0.1` with an optional port; anything else refused with why). `load_vertical` reads the shop folder's
  optional `sites.yaml` into `Vertical.allowed_sites` (absent: empty), so a broken one is a broken shop, as any file.
- **The registry** (`jobs/registry.py`): `JobRegistry.shop_sites(shop_id) -> tuple[str, ...]` and
  `any_shop_site(origin) -> bool`, from the talk-to-order shops (samples and the shops folder), read per request as
  shops already are (FR-007).
- **The web head** (`heads/livekit/web.py`):
  - `JoinApi`: a request from another website reads the body and is allowed only when `job_id` is talk to order and
    its origin is in `shop_sites(choice_id)`; every answer to an allowed one carries `Access-Control-Allow-Origin`
    (the origin) and `Vary: Origin`; any other is the existing 403. `OPTIONS` answers 204 with the CORS headers
    (methods `POST`, header `content-type`, max age 600) for an origin in `any_shop_site`, else 403. Phone calls and
    every other route are unchanged (FR-004).
  - `CallStarts`: per address (the admin panel's rule, moved to a shared `client_address`), the start times in the
    last 600 s; `allowed(address)` before a start, `started(address)` after a 200; over the limit, 429 `too_many`.
    The limit is `Settings.call_starts_per_10_min` (`ORDER_AGENT_CALL_STARTS_PER_10_MIN`, default 5).
  - `ShopFile` (`widget.js`) and `LiveKitPageFile` for `vendor/` add `Access-Control-Allow-Origin: *`.
- **The store and the panel** (`shops/store.py`, `heads/livekit/admin.py`, `page/admin/`): `ShopView.sites`;
  `ShopStore.save_sites(shop_id, sites, *, admin)` (admin only, not samples; checked with `Sites`; staged then
  replaced under the store's lock); `POST /api/admin/shops/{id}/sites` (admin). The page shows the list to owners,
  and to the admin a box with one address per line and Save (`sitesFromText` in admin.js, tested in node).
- **The guide and the test page**: `docs/widget.md`; `examples/other-site/index.html` (its own cart, written from the
  guide). A jsdom check (scratch, as spec 021's) serves it on a second port against the real web app: listed gets a
  pass, unlisted is refused.

## Files

| File | Change |
|---|---|
| `order_agent/model/sites.py` | new: `Sites`, `canonical_origin` |
| `order_agent/model/vertical.py` | `Vertical.allowed_sites`, read from `sites.yaml` |
| `order_agent/jobs/registry.py` | `shop_sites`, `any_shop_site` |
| `order_agent/heads/livekit/web.py` | cross-site join, preflight, `CallStarts`, public file headers |
| `order_agent/heads/livekit/admin.py` | `client_address` (shared), the sites endpoint |
| `order_agent/shops/store.py` | `ShopView.sites`, `save_sites` |
| `order_agent/heads/livekit/page/admin/admin.js`, `index.html` | the list |
| `order_agent/config.py` | `call_starts_per_10_min` |
| `docs/widget.md`, `examples/other-site/index.html`, README, `docs/admin-panel.md` | the guide, the test page |
| `tests/test_sites.py`, `tests/test_widget_other_sites.py`, admin tests | new tests |

## Review focus

1. A cross-site request that is not an allowed talk-to-order start must never get a pass, or be readable.
2. The origin compare: exact (scheme, host, port); `https://shop.example.com.evil.com` and `http://` versions refused.
3. The count: per caller behind the proxy, not per proxy; refused and busy starts not counted; memory bounded.
4. Owners cannot change the list, by the page or by the API.
5. Our own pages (no Origin, or our own) behave exactly as before.
