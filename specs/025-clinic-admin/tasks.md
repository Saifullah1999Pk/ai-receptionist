# Tasks: A clinic in the admin panel

Each task: write the tests, see them fail, write the code, see everything pass, commit. Offline except T009 (a
text-mode call on Gemini's free tier); no Ollama.

## Phase 1: The model and the registry (foundational)

- [x] T001 `tests/test_practice.py` (RED): `Practice.staff_whatsapp` (absent: None; a Pakistani mobile number kept as
  +923XXXXXXXXX; anything else refused naming the field); `missing_parts` (names only what is missing of address,
  phone, a provider, a service); then `order_agent/model/practice.py` (GREEN).
- [x] T002 `tests/test_front_desk_shops.py` (RED): the front desk offers shops-folder businesses beside the samples,
  read afresh (a new one seen on the next `page_data`); a broken or unfinished one skipped, its reason in
  `shop_problems()`, logged once, the others offered, `check()` passing (SC-004); an id a sample uses skipped; a broken
  sample still stops `check()`; talk-to-order never lists a front-desk folder, nor reports it as a problem (FR-010);
  then `order_agent/jobs/registry.py` (GREEN).
- [x] T003 `tests/test_front_desk_shops.py` (RED): the staff number (FR-011, SC-003): a business's own number used;
  a shops-folder business without one never gets the head's `staff_number`, even with `sample: true` in its file;
  a sample still gets it; then `registry.py` (GREEN).

## Phase 2: User Stories 1 and 2 - the admin makes a clinic, the owner keeps it (P1)

- [x] T004 [US1] `tests/test_desk_store.py` (RED): `create(..., job="front_desk", provider_word=...)` writes the
  folder whole (vertical, standard policies, practice from the standard file, owners); ids used by any shop, clinic or
  sample refused; `entries()` lists it with `job` and the "needs" line; the menu side unchanged for shops; then
  `order_agent/shops/store.py`, `standard/front-desk-policies.yaml`, `standard/front-desk-practice.yaml` (GREEN).
- [x] T005 [US2] `tests/test_desk_store.py` (RED): `read()` gives a `DeskView`; `save()` of details, providers,
  services and booking after the agent's checks; ids kept and made (FR-007); every refused save (a rule broken, stale,
  unknown part) leaves the files byte-for-byte (SC-002); history of the practice and `restore()`; `save_sites`
  refused for a front desk; a sample front desk read-only (FR-013); then `store.py` (GREEN).

## Phase 3: User Story 3 - the safety rules stay the admin's (P2)

- [x] T006 [US3] `tests/test_desk_store.py` (RED): an owner's change of the emergency number or words, currency,
  time zone or limits refused with nothing written, by a save and by a restore; the admin's works, and the limits
  reach `policies.yaml`; then `store.py` (GREEN).

## Phase 4: The web head and the page (US1, US2, US3, US4)

- [x] T007 `tests/test_admin_web.py` (RED): create with `job` and `provider_word`; read answers the DeskView with
  `calendar` ("google" only with a calendar for the id and a key file); an owner sees only their own front desk; the
  sites endpoint refuses a front desk; then `order_agent/heads/livekit/admin.py` (GREEN).
- [x] T008 `tests/js/admin_check.mjs` via `tests/test_admin_page_js.py` (RED): `parseRanges`, `formatRanges`,
  `deskStateFromView`, `deskToEdit` (ids kept, new ones left to the server, an owner's edit without admin-only parts,
  the admin's with them, an empty fee as none); then `page/admin/admin.js` with the desk editor, the kind choice on the
  new-business form, the removal warning, the bookings line, `admin.css` (GREEN). A jsdom run of the page (scratch, as
  spec 021) against the real web app: make, edit and save a front desk.

## Phase 5: Proof, docs, polish

- [x] T009 SC-001: a text-mode call to a dentist made through the store (the panel's code), then the fee changed and
  a second call; recorded in research.md.
- [x] T010 `docs/admin-panel.md` (front desks), `docs/clinic.md` (the staff number per business, the panel),
  README (what works, the count).
- [x] T011 Full suite; secrets scan; push; pull request; review; fixes. No merge without Saif's OK.

## Dependencies

T001 first, then T002, T003 (same file). T004 after T001; T005, T006 after T004 (same file). T007 after T005. T008
after T007. T009 after T003 and T005. T010, T011 last.
