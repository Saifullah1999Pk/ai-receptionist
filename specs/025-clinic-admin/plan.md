# Implementation Plan: A clinic in the admin panel

**Branch**: `025-clinic-admin` (from `main` 1d5f367) | **Date**: 2027-01-02 | **Spec**: [spec.md](spec.md)

**Architecture:** one store with a part per kind of business (approach A of the design). The shops folder already holds
one folder per business; `vertical.yaml`'s `job` says which kind it is. The menu part is today's code, moved as it
is; the practice part is new and uses the agent's own models and job as its check. The registry's front desk reads
the shops folder as talk-to-order does; the staff number is chosen where the front-desk job is built. No new layer,
no new dependency.

**Constitution check:** passes.
- I (headless MVC): the practice rules stay in `model/practice.py`; the store writes files and checks them with the
  model and the job; the web head only speaks HTTP; the page only turns boxes into fields.
- II (code decides): every rule a save must meet is the agent's own check (`Practice`, `FrontDeskJob`). The
  emergency words, a safety rule, are admin-only.
- III (test-first): each task's tests are written and seen failing first.
- IV (evidence): SC-001 is a text-mode call, recorded in research.md.
- V (free, safe, honest): nothing paid; no key or calendar id in a page; questions go only to the business's own
  staff.

**Technical context:** Python 3.12+, pydantic 2, PyYAML, Starlette (the web head), plain JavaScript for the page
(tested in node with `vm`, as spec 021). Tests: pytest, `tests/js/*.mjs` run by pytest.

## Design

- **Model** (`model/practice.py`): `Practice.staff_whatsapp: str | None` (checked with `whatsapp_number`, kept as
  +923XXXXXXXXX). `missing_parts(raw: dict) -> list[str]`: which of address, phone, a provider, a service a
  practice file still lacks, for the "needs" line (FR-002).
- **Registry** (`jobs/registry.py`):
  - `_TalkToOrder._folder_shops` skips shops-folder folders whose `vertical.yaml` job is `front_desk` (FR-010).
  - `_FrontDesk(verticals_dir, shops_dir, clock)`: samples strict, as today; shops-folder businesses each on its own
    (`load_business`, then the job built with stand-ins); one that fails, or whose id a sample uses, is skipped, its
    reason logged once and kept; `problems()`; `JobRegistry.shop_problems()` returns both jobs' problems (FR-009).
  - Staff number (FR-011): `_job` uses `practice.staff_whatsapp`; the head's `staff_number` (the server setting)
    only for a business from the samples folder, decided by where it was read, not by its `sample:` flag.
- **Store** (`shops/store.py`): the folder's kind from `read_header`.
  - `ShopEntry.job`; `entries()` lists front desks with their name from `practice.yaml` and their error (the
    "needs" line, or the check's reason).
  - `read()` returns a `DeskView` for a front desk: `id, editable, job, currency, timezone, version, details{name,
    address, phone, staff_whatsapp, provider_word, hours}, providers, services, booking, emergency, limits`.
  - `create(..., job="talk_to_order", provider_word="doctor")`: for `front_desk`, `vertical.yaml` (kind `clinic`, the
    four capabilities), `standard/front-desk-policies.yaml`, `practice.yaml` from `standard/front-desk-practice.yaml`
    (emergency 1122 and words, booking defaults) plus the given fields, `access.yaml`.
  - `save()` for a front desk: edit keys `details, providers, services, booking` (anyone) and `currency, timezone,
    emergency, limits` (admin only, refused for an owner when changed); ids given kept, others made from names
    (`_give_ids`, per list); staged; checked by `load_business` and building `FrontDeskJob` with stand-in
    connectors; `practice.yaml` (and `policies.yaml` when the limits changed) replaced all or nothing; history
    `practice-<stamp>.yaml`. `restore()` and `history()` by the folder's kind. `save_sites` refused for a front desk.
- **Web head** (`heads/livekit/admin.py`): `_create` passes `job` and `provider_word`; `_read_shop` adds `calendar`
  (`"google"` when the settings have a calendar for the id and a key file, else `"file"`) for a front desk (FR-012).
- **Page** (`page/admin/admin.js`): the new-business form gets a kind choice and the provider word; `showShop` draws
  the desk editor for `job == "front_desk"`: details, providers (cards), services (cards, a tick box per provider),
  booking, and for the admin the emergency settings, currency, time zone and limits. Pure helpers on `AdminCore`:
  `parseRanges`, `formatRanges`, `deskStateFromView`, `deskToEdit`; a warning on removing a provider. No websites
  card for a front desk.

## Files

| File | Change |
|---|---|
| `order_agent/model/practice.py` | `staff_whatsapp`; `missing_parts` |
| `order_agent/jobs/registry.py` | front desk reads the shops folder; talk-to-order skips front desks; staff number |
| `order_agent/shops/store.py` | kinds; `DeskView`; create, read, save, history, restore for front desks |
| `order_agent/heads/livekit/admin.py` | create fields; `calendar` on read |
| `order_agent/heads/livekit/page/admin/admin.js`, `admin.css` | the desk editor |
| `standard/front-desk-policies.yaml`, `standard/front-desk-practice.yaml` | new: what a new front desk starts with |
| `docs/admin-panel.md`, `docs/clinic.md`, README | front desks in the panel; the staff number per business |
| tests: `test_practice.py`, `test_front_desk_shops.py` (new), `test_desk_store.py` (new), `test_admin_web.py`, `tests/js/admin_check.mjs` | new tests |

## Review focus

1. An owner must not change an admin-only part (emergency number or words, currency, time zone, limits) by any edit
   shape: a changed value, a missing key, an extra key, a restore of an old version.
2. A refused save writes nothing: `practice.yaml`, `policies.yaml` and `history/` byte-for-byte as before.
3. A panel-made business never gets the server's staff number, whatever its files say (`sample: true` by hand).
4. A broken or unfinished front desk in the shops folder never stops the agent, hides another business, or shows as a
   broken shop on the menu side.
5. Given ids are kept through renames; a new provider whose name makes an id already used gets `-2`.
