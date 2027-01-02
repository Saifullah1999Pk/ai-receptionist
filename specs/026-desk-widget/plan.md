# Implementation Plan: The widget on a clinic's own website

**Branch**: `026-desk-widget` (from `main` ea426a7) | **Date**: 2027-01-02 | **Spec**: [spec.md](spec.md)

**Architecture:** spec 024's pieces, widened from one job to two. The list is read with the rest of a front desk's
folder; the registry answers "which websites may start this job's calls for this business"; the web head asks it; the
widget gets a second start. No new layer or dependency.

**Constitution check:** passes. I: the list stays in `model/sites.py`, read by the practice loader; the head only
checks. II: the LLM is not involved. III: tests first. IV: SC-001 in a real browser. V: free; no secret in a page.

## Design

- **Model** (`model/practice.py`): `Business.allowed_sites: tuple[str, ...]`, read by `load_business` from the
  optional `sites.yaml` with `Sites` (a broken one is a broken business).
- **Registry** (`jobs/registry.py`): `JobRegistry.call_sites(job_id, choice_id) -> tuple[str, ...]` (talk to order:
  the shop's; front desk: the business's; anything else: none) and `any_call_site(origin) -> bool` (any list of
  either kind), replacing `shop_sites` / `any_shop_site`.
- **Web head** (`heads/livekit/web.py`): `_listed` allows a cross-site body whose `job_id` is talk to order or the
  front desk and whose origin is in `call_sites(job_id, choice_id)`; the preflight uses `any_call_site`. The rest
  (CORS headers, the limit, busy, refusals) unchanged.
- **Store and panel** (`shops/store.py`, `page/admin/admin.js`): `save_sites` no longer refuses front desks;
  `DeskView.sites`; the desk editor shows the websites card as shops do.
- **Widget** (`page/shop/widget.js`): `FrontDesk.start({business, mount?})`; the job and button text come from the
  start used; only the talk-to-order start registers the cart's RPC methods; a second start on a page is ignored.
- **Docs**: `docs/widget.md` front-desk section; `examples/other-site/clinic.html`; `docs/admin-panel.md` (the
  websites card now for front desks), README.

## Files

| File | Change |
|---|---|
| `order_agent/model/practice.py` | `Business.allowed_sites` |
| `order_agent/jobs/registry.py` | `call_sites`, `any_call_site` |
| `order_agent/heads/livekit/web.py` | the cross-site start for the front desk |
| `order_agent/shops/store.py`, `page/admin/admin.js` | a front desk's websites |
| `order_agent/heads/livekit/page/shop/widget.js` | `FrontDesk.start` |
| `docs/widget.md`, `docs/admin-panel.md`, `examples/other-site/clinic.html`, README | the guide and test page |
| tests: `test_sites.py`, `test_widget_other_sites.py`, `test_desk_store.py`, `test_admin_web.py`, `tests/js/*` | new tests |

## Review focus

1. A site on one kind's list must not start the other kind's calls, nor another business's.
2. The front desk's pass from another site must be readable only by the listed origin.
3. The widget in front-desk mode registers no cart RPC; the shop mode is byte-for-byte as before in behaviour.
4. Owners cannot change a front desk's list.
