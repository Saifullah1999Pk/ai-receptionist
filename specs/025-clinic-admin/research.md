# Research: A clinic in the admin panel

Decisions for the plan. "My call" marks choices made without Saif, for him to check.

## R1. One store with a part per kind (the design's approach A)

- **Decision:** `ShopStore` reads each folder's job from `vertical.yaml` and uses the menu part or the practice part.
  Locking, staging, the all-or-nothing replace, owners and history are shared.
- **Why:** those parts were hardened by five review rounds in spec 021; a second store would copy them.
- **Alternatives:** a separate clinic store and routes (double code); a YAML text box (not a panel).

## R2. Which businesses get the server's staff number (builder check; my call)

- **Decision:** only those read from the samples folder (the repository's `verticals/`). The registry knows where each
  business came from; the `sample:` flag in a file is not trusted for this.
- **Why:** `ORDER_AGENT_STAFF_WHATSAPP` is one number; a second business would send its callers' details to the
  first one's staff. A business sets its own number in the panel; without one, the agent already gives the caller
  the business's phone number.
- **Alternatives:** per-business server setting (`id=number` pairs), as calendars: keeps a phone number the owner
  knows away from the owner, for no safety gain.

## R3. A removed provider or service (builder check; my call)

- **Decision:** removal is allowed; the page warns that bookings with them stay in the calendar and must be moved or
  cancelled there. No retired names are kept.
- **Found in the code:** `describe()` falls back to the id; find, cancel and confirm work; a move is refused by
  `why_not` ("There is no doctor ..."). So the agent stays honest; only the spoken name becomes the id.
- **Alternatives:** keep retired names (a new field and its rules); refuse removal while bookings exist (the store
  would need the calendar and its key).

## R4. Admin-only parts and restores

- **Decision:** currency, time zone, emergency (number and words) and limits are admin-only. An owner's edit that
  changes any of them is refused; an edit that leaves one out keeps the current value. A restore is a save, so an
  owner's restore of a version with other emergency words is refused, as a restore of another currency is today.
- **Why:** the emergency line is checked in code (constitution II); an owner removing a word would weaken it.

## R5. What a new front desk starts with

- **Decision:** two files in `standard/`: `front-desk-policies.yaml` (the clinic demo's policies, worded for any
  practice) and `front-desk-practice.yaml` (emergency number 1122 and the demo's words; booking 60 minutes' notice,
  14 days ahead). The kind is `clinic`, the capabilities the demo's four. *My call: Pakistan's emergency number, as
  PKR is the currency default.*
- **Unfinished:** `practice.yaml` is written with an empty address and phone and no providers or services; the store
  lists it with "needs its address, phone, a provider and a service: add them and save", naming only what is
  missing. The registry skips it (its check fails) and logs the reason once, as any skipped shop.

## R6. Where bookings go, on the business's page

- **Decision:** `GET /api/admin/shops/{id}` adds `calendar: "google" | "file"` for a front desk, from the settings
  (`calendars` has the id, and `google_key_file` is set). The page says "Bookings: Google Calendar" or "Bookings: kept
  in a file on the server (ask the admin to link a Google Calendar)".
- **Why:** without it an owner cannot tell whether their bookings reach a calendar they can see (builder check).

## The analysis (speckit-analyze, before implementing)

Every FR and SC has a task (FR-001 T004; FR-002 T001, T004; FR-003 T005, T008; FR-004 T006; FR-005 to FR-008 T005;
FR-009, FR-010 T002; FR-011 T003; FR-012 T007, T008; FR-013 T005, T007, T008; SC-001 T009; SC-002 T005, T006; SC-003
T003; SC-004 T002; SC-005 T011). Two findings, fixed: the design said the server's staff number follows the
`sample:` flag while the plan decides by where the business was read (the design now says the plan's, the safer);
FR-013's "samples cannot be changed" had no test (added to T005). No constitution conflict.

## The page in a real browser (T008)

Headless Edge (playwright-core, outside the repository) against the real web app (admin panel and call API, an empty
shops folder, the suite's fake LiveKit): the admin signs in, picks "A front desk", makes a dentist with the provider
word "dentist"; the editor says "Bookings: kept in a file on the server"; the admin fills in the address, phone, staff
number, Monday desk hours, adds a dentist (name, role, fee, two Monday ranges) and a service ticked for them, and
saves: "Saved. The next call uses it.", the dentist shown with the id `dr-hina-aslam`, and `/api/livekit/jobs`
offers the business under the front desk. Overlapping hours are refused with the reason; removing the dentist warns
that their bookings stay in the calendar. No page errors. Found and fixed while writing it: a service's tick boxes
showed a new provider's name only after a redraw; they now follow the name as it is typed.

## SC-001: a dentist made through the store, in text mode (T009)

2027-01-02, Gemini's free tier (gemini-3.5-flash-lite), `livekit_textsim.py` with `ORDER_AGENT_SHOPS_DIR` set to a
scratch shops folder. The made-up Pearl Dental was created and saved through `ShopStore` (the panel's code, as an
owner): one dentist, Dr Hina Aslam, 10:00-13:00 Monday to Saturday, fee 3500; one service, a 30-minute check-up.

- Call 1: "Who are your dentists?" -> "Our dentist is Dr Hina Aslam." "How much is a check-up with her?" -> "A dental
  check-up with Dr Hina Aslam is 3500 rupees." "Which times are free on Monday?" -> "On Monday the 4th, Dr Hina Aslam
  has ten o'clock, ten thirty, and eleven o'clock free in the morning." (inside her hours).
- The owner set the fee to 4200 through the store. Call 2, same process setting, no restart: "How much is a dental
  check-up?" -> "A dental check-up with Dr Hina Aslam is 4200 rupees." 3500 was not said.

## The review (2027-01-02)

One full review of the branch: no critical findings; 1 important and 4 minor, all fixed test-first (12 new tests).

- **Important:** one front desk broken by hand (a time zone like `Asia/Kar*chi`, which the system refuses with
  `OSError`, not the "unknown zone" error; or a deeply nested file, `RecursionError`) made the admin's whole list
  fail, hiding every business in the panel. The agent was not affected (the registry skipped it). Fixed: the
  practice model and the store treat `OSError` as an unknown time zone; reading a file treats `RecursionError` as
  unreadable; a front desk's entry catches anything its check raises and names it, as the menu side already did.
- The provider word was checked only when a business was made; now on every save too (it goes into the agent's
  words). A staff number of only spaces is now "none", not refused. The reason shown no longer holds a server path.
- Ids across the two kinds: a hand-made shops-folder folder that takes a sample's id of the other kind (a menu named
  `demo_clinic`) is now skipped by the registry too, as the store already showed it.
- **Re-review 1:** the important finding was only partly fixed. An impossible date in `practice.yaml`, a deeply
  nested `vertical.yaml`, or a null in a file name still made the list fail. Fixed: reading a file treats any
  `ValueError` as unreadable; a header that cannot be read is treated as a shop's (whose checks name it); a front
  desk's entry is listed with a reason whatever its files hold. The menu side's time zone check treats `OSError` too
  (no server path in a shop's reason). 4 more tests.
- **Re-review 2: "Ready to merge".** Left as they are (minor, contrived hand edits, in the menu side's code from spec
  021, not this change): YAML type tags in a hand-edited `menu.yaml` (`!!bool abc`, `!!timestamp abc`) or a name
  that is half a UTF-16 pair can still make the admin's list fail; a front desk whose `vertical.yaml` is broken is
  listed as a shop whose menu cannot be read.
