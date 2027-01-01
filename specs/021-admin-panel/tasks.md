# Tasks: An admin panel for shops and their menus

Each task: write the tests, see them fail, write the code, see everything pass, commit. Offline unit tests; no Ollama.

## Phase 1: Setup

- [x] T001 `order_agent/config.py` settings `shops_dir`, `admin_user`, `admin_password`, `session_secret`
  (`ORDER_AGENT_SHOPS_DIR`, `ORDER_AGENT_ADMIN_USER`, `ORDER_AGENT_ADMIN_PASSWORD`, `ORDER_AGENT_SESSION_SECRET`);
  `shops/` in `.gitignore`; `standard/policies.yaml` (copy of `verticals/pizza/policies.yaml`).

## Phase 2: Foundational - the shops folder in the registry (FR-001, FR-008)

- [x] T002 `tests/test_shop_store.py` then `order_agent/jobs/registry.py`: `JobRegistry(..., shops_dir)` offers the
  samples and the shops; a shop that fails to load or whose `Shop.id` (data-model.md) is taken is skipped and
  reported, the others work; the samples stay strict.

## Phase 3: User Story 1 - The admin adds a shop (P1)

- [x] T003 [US1] `tests/test_shop_store.py` then `order_agent/shops/store.py` `ShopStore.create`: a shop from
  `Shop.id`, `Shop.name`, `Shop.currency`, `Shop.timezone` (data-model.md), the standard policies and an empty menu,
  built in a temporary folder and renamed into place; a taken id refused.
- [x] T004 [P] [US1] `tests/test_admin_accounts.py` then `order_agent/shops/accounts.py`: scrypt hashes
  (`Owner.hash`), `add_owner` with a one-time password (`Owner.password`), `remove_owner`, `Owner.user` rules and
  uniqueness (data-model.md).

## Phase 4: User Story 2 - An owner keeps their menu up to date (P1)

- [x] T005 [US2] `tests/test_shop_store.py` then `ShopStore.read`, `save`, `history`, `restore`: a save passes the
  agent's checks or writes nothing (FR-002, FR-003); stale when `Shop.version` changed; `Item.id` and `Topping.id`
  kept and made from the name when new; `Item.price`/`Item.sizes` rules (data-model.md); the last 10 versions kept;
  `Shop.currency`, `Shop.timezone` and the policy limits change only in an admin's save (FR-004).

## Phase 5: User Story 3 - No one else gets in (P1)

- [x] T006 [P] [US3] `tests/test_admin_sessions.py` then `order_agent/shops/sessions.py`: signed sessions with
  `Identity.role`, `Identity.shop`, `Identity.stamp`, `Identity.expires` (data-model.md); a changed byte, an expired
  one or an old stamp is refused.
- [x] T007 [US3] `tests/test_admin_accounts.py` then `Accounts.check` and `Lockout` (`Lockout.misses`,
  `Lockout.pause`, data-model.md); the admin from the settings; `change_password` at least `Owner.password`'s length.

## Phase 6: The web side (US1-US3)

- [x] T008 [US1] [US2] [US3] `tests/test_admin_web.py` then `order_agent/heads/livekit/admin.py` and its routes in
  `register_livekit`: every endpoint of contracts/admin-api.md; 401 without a session, 404 for another shop, 403/415
  for a change from another site or not JSON, 503 when not set up; no secret in any answer.
- [x] T009 [US1] [US2] `order_agent/heads/livekit/page/admin/` (`index.html`, `admin.css`, `admin.js`):
  sign in, shop list (with broken shops for the admin), shop editor, history, owners, password;
  `tests/test_admin_page_js.py` + `tests/js/admin_check.mjs` check its pure functions with node (an id from a name,
  the form to an Edit, text only into the page).

## Phase 7: Polish

- [x] T010 SC-001: a shop made through the store gets a scripted text-mode order at its changed price
  (`livekit_textsim.py`, Gemini's free tier); the result in `specs/021-admin-panel/research.md`.
- [ ] T011 `README.md` (settings, the panel, the proxy step) and `docs/admin-panel.md`; the unit test count; the
  full suite; secrets scan; push; pull request; CI; review; fixes. Saif merges.

## Dependencies

T001 first. T002 before T003. T003 before T005. T004, T006 in parallel with T005. T007 after T004 and T006. T008 after
T003-T007. T009 after T008. T010 after T005. T011 last.
