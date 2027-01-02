# A clinic in the admin panel: design

Written 2027-01-02 after PRs #27 (admin panel), #28 (clinic front desk) and #29 (widget on other sites) merged and
were deployed. Saif: "just keep working until u really need me for something. we already have a roadmap right". This
is the next item on that roadmap: the clinic design (2027-01-02-clinic-receptionist-design.md) lists "Editing a clinic
in the admin panel (PR #27 edits restaurant menus): later", and it is the step I recommended. It is spec 025. Items
marked "my call" are mine, for Saif to check while reading.

## Intent

Awais (2027-01-01) asked for a backend admin panel "so that it can run for any site", and (2027-01-02) for a clinic
and dentist receptionist. Today the two do not meet:

- The admin panel creates and edits only restaurants (a menu).
- The front desk offers only the sample folders in the repository (`verticals/`). A clinic folder copied into the
  shops folder by hand is never offered, and the restaurant side lists it as a broken shop.

So a new clinic still needs a code change and a deploy. This step lets the admin create a clinic or a dentist in the
browser, and its owner edit the doctors, their hours and fees, the services and the clinic's details, with the next
call using the change. That is the "businesses are folders" line from spec 023, made true for the panel.

## Goals

1. The admin creates a front-desk business (a clinic, a dentist) from the panel: no code change, no restart.
2. An owner or the admin edits its details (name, address, phone, what its providers are called, the desk's hours),
   its providers (name, other names, role, fee, hours per weekday), its services (name, minutes, fee, which
   providers) and its booking rules (notice, days ahead).
3. The next call to that business uses the change; the call page lists it under "Call a business's front desk".
4. Nothing the panel saves can break the agent: every save passes the same checks the agent runs when it builds the
   front-desk job, or is refused with a plain reason, and nothing is written.
5. A broken or unfinished business in the shops folder never stops the agent or hides the others; the admin sees why
   it is not offered.
6. Provider and service ids never change once given, so existing bookings keep pointing at the right doctor.
7. A caller's question reaches only that business's own staff, never another business's.

## Non-goals (this spec)

- The widget on a clinic's own website. Spec 024 allows other sites only for talk-to-order; a clinic would need its
  own widget. Later.
- Choosing the Google Calendar in the panel. It stays a server setting (`ORDER_AGENT_CALENDARS`), because it is tied
  to a service account's key on the server. The panel only says where the business's bookings are kept.
- Editing the policies' rules (the enforced safety rules) or the capabilities. A new business gets the standard set.
- Kinds of front desk beyond a practice (a salon without the care-safety rules): the standard set is the practice's.
- Several calls at once, payments, reminders, a real phone number.

## Anti-goals

- A save that leaves a business the agent cannot load, or that quietly changes which doctor a booking belongs to.
- An owner weakening the safety rules: the emergency number and its words are the admin's to change, not the
  owner's.
- One owner reading or changing another business; a password or key in a page, a log or the repository.
- A second copy of the admin panel for clinics. One store, one set of routes, one page, with a part per kind.

## Approaches considered

| Approach | What it is | Trade-off |
|---|---|---|
| **A. One store, a part per kind (chosen)** | `ShopStore` finds each folder's job from `vertical.yaml` and hands the details file to a small part for that kind: the menu part (today's code, moved) or the practice part (new). Routes, owners, history and the page's frame are shared. | The store's file grows, but the two kinds cannot drift apart on locking, staging, history or owners. The next kind is a third part. |
| B. A separate clinic store and routes | `ClinicStore`, `/api/admin/clinics/...`, a second page section | Fastest to write without touching the menu code, but doubles the locking, staging and history code, which is where the earlier reviews found the bugs. |
| C. A text box with the clinic's YAML | The panel shows `practice.yaml` as text; a save is checked like any other | Least code, but an owner editing YAML is not an admin panel, and one wrong indent is a refused save with a technical reason. |

**Chosen: A (my call)**, because the locking, staging and all-or-nothing replace were hardened over five review
rounds in spec 021, and A reuses exactly that code for the clinic.

## How it works (decided)

- **Which kind a folder is:** its `vertical.yaml` `job` (`front_desk`, or the default talk-to-order), read with the
  existing `read_header`. The restaurant side skips front-desk folders (they are not broken restaurants); the front
  desk reads them.
- **The front desk reads the shops folder** (`ORDER_AGENT_SHOPS_DIR`) beside the samples, each business on its own:
  one that fails its checks is skipped, logged once and reported to the admin, as shops are (spec 021 FR-008). The
  samples stay strict at start. Ids are unique across samples and the shops folder (folder names are already unique;
  a shops-folder id that a sample uses is skipped, as for shops).
- **Making one:** the admin picks "A front desk (appointments)" beside "A shop (orders)", and gives the id, name,
  currency and time zone, plus what the providers are called (doctor, dentist). The folder gets `vertical.yaml`
  (`job: front_desk`, kind `clinic`, the four capabilities `practice_info, appointments, staff_handover,
  care_safety`), the standard front-desk policies (a new `standard/front-desk-policies.yaml`, the clinic demo's with
  its wording made general), an empty owners file, and a `practice.yaml` with the emergency number 1122 and the demo's
  emergency words, no providers and no services. *My call: the emergency defaults are Pakistan's, as the currency
  default is; the admin changes them.*
- **Unfinished:** until it has an address, a phone, a provider and a service, the business is listed with "needs its
  address, phone, a provider and a service: add them and save" (the wording names only what is missing) and is not
  offered, like a shop without a menu.
- **Who edits what (my call):** an owner edits the details, providers, services and booking rules. Only the admin
  changes the currency, the time zone, the emergency number and words, and the limits (call minutes, answer seconds),
  as for shops. The emergency line is a safety rule (constitution II), so an owner cannot remove a word from it.
- **Ids:** a new provider's or service's id is made from its name once ("Dr Ayesha Khan" -> `dr-ayesha-khan`, then
  `-2` if used) and never changed by later edits, as for menu items.
- **Removing a provider or service** is allowed. A booking that names one is still found, cancelled and confirmed by
  the agent (it describes it by the id); moving it is refused, as the agent refuses any time with a provider it does
  not have. The store cannot see the calendar, so the page warns on removal: "Bookings with them stay in the calendar:
  move or cancel them there." *(Builder check; my call: no retired names kept, no calendar look-up from the panel.)*
- **The staff's WhatsApp number (builder check; my call):** `ORDER_AGENT_STAFF_WHATSAPP` is one number for the whole
  server, so a second business would pass its callers' names and questions to the first one's staff. Each business
  gets an optional `staff_whatsapp` in `practice.yaml` (a Pakistani mobile number, checked as the setting is), which
  its owner edits. The server setting is used only for the sample businesses, the repository's folders, decided by
  where the business was read from (a `sample:` line in a file is not trusted for this). A business with no number of its own gives the caller its phone
  number, as the agent already does when nobody can be told. The choice is made where the job is built, from the
  business, not in the head.
- **Where bookings go:** the business's page in the panel says "Bookings: Google Calendar" when the server has a
  calendar for its id and the key file, else "Bookings: kept in a file on the server (ask the admin to link a Google
  Calendar)". Read-only, from the settings; no id or key shown.
- **Saving:** the page sends the whole practice with the version it started from (SHA-256 of `practice.yaml`). The
  store builds the folder in `.staging/`, checks it with `load_business` and by building the front-desk job with
  stand-in connectors (as the agent does), then replaces `practice.yaml` (and `policies.yaml` when the admin changed
  the limits) with the same all-or-nothing replace the menu uses. A stale version is refused with "reload".
- **History:** the practice before each save is kept in `history/` (`practice-<time>.yaml`, the last 10), and can be
  brought back, as menus can.
- **The page:** when the shop read is a front desk, the page draws the clinic editor instead of the menu:
  - Details: name, address, phone, the staff's WhatsApp number, provider word, the desk's hours per weekday (one box per day, "09:00-21:00",
    empty for closed).
  - Providers: one card each with name, other names (comma-separated), role, fee, and hours per weekday (one box per
    day, several ranges comma-separated: "10:00-14:00, 16:00-20:00"). Add and remove.
  - Services: name, minutes, fee (empty: the provider's fee), and a tick box per provider. Add and remove.
  - Booking: notice minutes, days ahead.
  - The admin also sees currency, time zone, emergency number and words, limits.
  - History and owners as for shops. No websites card: the widget is not for front desks yet.
- **What the server checks, not the page:** every rule is the agent's own (`Practice` and the job); the page only turns
  boxes into the file's fields and shows the server's reason when a save is refused.

## What is left to the builder

- The exact split of `store.py` into the shared part and the two kind parts, and their names.
- The wording of refusals, as long as each says what to change.
- How the page lays out the provider cards and the hour boxes, within the current admin page's style.

## Done when

- In the panel, the admin creates a dentist, adds a dentist and a service with hours, and gives the owner a sign-in;
  the owner changes a fee; a text-mode call to that business then offers the new provider's free times and says the
  new fee. No restart, no code change.
- A broken `practice.yaml` in the shops folder leaves the agent starting, the other businesses offered, and the
  reason shown to the admin.
