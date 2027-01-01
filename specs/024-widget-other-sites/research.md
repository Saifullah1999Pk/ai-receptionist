# Research: spec 024

## Decisions

See the design ([2027-01-02-widget-other-sites-design.md](../../docs/superpowers/specs/2027-01-02-widget-other-sites-design.md)):
CORS on the one cross-site request (approach A), the list per shop in `sites.yaml`, admin-only edits, 5 call starts
per 10 minutes per address from the settings.

## Analysis (speckit-analyze, 2027-01-02)

FR-001 T001; FR-002 to FR-005 T003; FR-006 T005; FR-007 T002, T005; FR-008 T004; FR-009, FR-010 T006. SC-001 T006;
SC-002 T003; SC-003 T004; SC-004 T005; SC-005 T007. Story 1 scenario 4 (the cart gets the order) has no new task: the
widget's code does not change, and its existing tests (`tests/test_shop_page_js.py`) cover the hand-off. No
constitution conflict.

## The other-address check (SC-001, 2027-01-02)

In a real browser: Microsoft Edge, headless, with a fake microphone, driven by `playwright-core` from a scratch folder
(not in the repository). jsdom could not do it: the widget loads the LiveKit client with `import()`, and jsdom's
`fetch` does not enforce CORS. The web app ran locally with the real `JoinApi` and files, a shops folder whose
`corner_cafe` listed `http://localhost:7882`, and the test suite's fake LiveKit, so no network call and no agent.
`examples/other-site/index.html` was served unchanged, except that `https://OUR-SERVER` became the web app's address
(`http://127.0.0.1:7881`: another origin).

- **From `http://localhost:7882` (listed):** the server's log shows `OPTIONS /api/livekit/join` 204, then
  `POST /api/livekit/join` 200. The page read the pass and went on to join the room, which then failed because the
  room is fake. The widget said "The call has ended."
- **From `http://localhost:7883` (not listed):** `OPTIONS /api/livekit/join` 403. The browser sent no POST, and the
  widget said "The ordering assistant cannot be reached. Please try again."

The rest of the call (the agent's voice and the order reaching `onOrder`) is the same widget as on our own demo page
(spec 015); the live end-to-end call on another address waits for a deploy.
