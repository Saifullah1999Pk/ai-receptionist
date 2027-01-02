# Tasks: The widget on a clinic's own website

Each task: write the tests, see them fail, write the code, see everything pass, commit. Offline; no Ollama.

## Phase 1: The list (foundational)

- [x] T001 `tests/test_sites.py` (RED): `load_business` reads `sites.yaml` (absent: empty; broken: a `PracticeError`
  naming the file); `JobRegistry.call_sites` for both jobs and `any_call_site` (a change seen on the next call; the
  other job's lists not mixed in); then `model/practice.py`, `jobs/registry.py` (GREEN; the old names' tests moved).

## Phase 2: User Stories 1 and 2 - a listed clinic site starts calls, others are refused (P1)

- [x] T002 [US1] [US2] `tests/test_widget_other_sites.py` (RED): a cross-site front-desk start allowed and readable
  for a listed origin and its business; refused for an unlisted origin, another business, a site on a shop's list,
  and a shop start from a clinic's site; the preflight for a clinic's site; the limit shared; then `web.py` (GREEN).
- [x] T003 [US1] `tests/js/` check of `widget.js` in node with a fake page (RED): `FrontDesk.start` asks for a
  `front_desk` call for its business, says "Talk to reception", registers no cart RPC; `TalkToOrder.start` as before;
  a second start ignored; then `widget.js` (GREEN).

## Phase 3: User Story 3 - the admin keeps a clinic's list (P2)

- [x] T004 [US3] `tests/test_desk_store.py`, `tests/test_admin_web.py` (RED): `save_sites` for a front desk (admin
  only; samples refused); `DeskView.sites`; the next start uses it; then `shops/store.py`, `page/admin/admin.js`
  (GREEN).

## Phase 4: Proof, docs

- [x] T005 `docs/widget.md`, `examples/other-site/clinic.html`, `docs/admin-panel.md`, README; the real-browser check
  from a second address (SC-001) in research.md.
- [x] T006 Full suite; secrets scan; push; pull request; review; fixes. No merge without Saif's OK.

## Dependencies

T001 first; T002 after T001; T003 on its own; T004 after T001; T005 after T002-T004; T006 last.
