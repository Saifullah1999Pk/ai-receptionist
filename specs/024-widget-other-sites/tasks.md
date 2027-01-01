# Tasks: The talk-to-order widget on other websites

Each task: write the tests, see them fail, write the code, see everything pass, commit. Offline; no Ollama.

## Phase 1: The list (foundational)

- [x] T001 `tests/test_sites.py` (RED): `canonical_origin` (FR-001 and the edge cases: trailing slash, capitals,
  ports, localhost, a path, `http://` elsewhere, look-alike hosts), `Sites` (at most 20, duplicates folded), and
  `load_vertical` reading `sites.yaml` (absent: empty; broken: a `VerticalError` naming the file); then
  `order_agent/model/sites.py` and `order_agent/model/vertical.py` (GREEN).
- [x] T002 `tests/test_sites.py` (RED): `JobRegistry.shop_sites` and `any_shop_site` for samples and the shops
  folder, a change seen on the next call (FR-007); then `order_agent/jobs/registry.py` (GREEN).

## Phase 2: User Stories 1 and 2 - listed sites start calls, others are refused (P1)

- [x] T003 [US1] [US2] `tests/test_widget_other_sites.py` (RED): the cross-site join (allowed and readable for a
  listed origin and its shop; refused for an unlisted origin, another shop, another job, a phone call); the preflight;
  our own pages unchanged; `widget.js` and the client module public; then `order_agent/heads/livekit/web.py` (GREEN).

## Phase 3: User Story 4 - limits on starting calls (P2)

- [x] T004 [US4] `tests/test_widget_other_sites.py` (RED): 5 starts then 429 with the message; another address free;
  the window passing; refused and busy starts not counted; the caller's address behind the proxy; the setting; then
  `CallStarts` in `web.py`, `client_address` shared with `admin.py`, `config.py` (GREEN).

## Phase 4: User Story 3 - the admin keeps the list (P2)

- [x] T005 [US3] `tests/test_shop_store.py`, `tests/test_admin_web.py`, `tests/test_admin_page_js.py` (RED):
  `save_sites` (admin only, not samples, wrong addresses refused, atomic), the endpoint, `ShopView.sites`, the next
  start uses it (SC-004), `sitesFromText`; then `shops/store.py`, `admin.py`, `page/admin/` (GREEN).

## Phase 5: The guide, the test page, polish

- [x] T006 `docs/widget.md` (FR-009), `examples/other-site/index.html` (FR-010), `docs/admin-panel.md`, README
  (what works, the module map, the count); the jsdom check on a second port (SC-001), written down in research.md.
- [ ] T007 Full suite; secrets scan; push; pull request; review; fixes. No merge without Saif's OK.

## Dependencies

T001, T002 first. T003 before T004 (same file). T005 after T002. T006, T007 last.
