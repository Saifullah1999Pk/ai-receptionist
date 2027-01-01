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

## The review (2027-01-02)

An independent review of 1c38cb2..c30266f. Fixed, with tests marked "the review of 2027-01-02":

1. The suite was red: `shops/store.py` imported pydantic, which the shops layer may not (the checks now go through
   `model/sites.py`'s `check_sites`).
2. The limit counted phone calls too, so `phone_tests.py` (a dozen starts in a row) would get 429: only the public
   start (`/api/livekit/join`) is limited now; phone calls are our own tool behind the login. The setting is in the
   README's table.
3. A deeply nested body raised a RecursionError (a 500): refused now, from another site and from our own pages.
4. 5. The guide: `https://*.livekit.cloud` and `'unsafe-inline'` styles in a CSP; the onOrder wait and "no audio" as
   defaults.
6. `:443` was kept (never matching a browser's Origin), and names in other letters were refused: default ports are
   dropped, and such names stored as punycode, as browsers send them.
7. A request's Origin was made plain before the compare (so "https://pizza.example.com/" matched): now compared exactly
   with the list, which is already kept as browsers write Origin.
8. The README says which paths must stay outside a login proxy for the widget, and what that opens.
10. IPv6 callers are counted by their /64.
11. `client_address` used the first of several `X-Forwarded-For` lines: now the last, which our proxy adds.
12. The admin sees a sample shop's list too (read only). SC-001's wording says how it was checked.

Accepted: every cross-site start and preflight loads the shops (as other public routes do; a cache if shops grow);
the Pipecat page's `/start` shares the one call slot and is not counted (it is the old page, not for the public).

### The re-review (2027-01-02)

Every finding fixed or accepted; "ready to merge". Its two minor new points, fixed with tests: names with ß, ς or the
zero-width joiners are refused with a request for their `xn--` form (Python's IDNA 2003 codec and browsers' UTS 46
write them differently, so such an entry would never match); an IPv4 caller seen as `::ffff:a.b.c.d` on a dual-stack
server is counted by its IPv4 address, and loopback as itself, not in one shared `::/64`.
