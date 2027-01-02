# Research: The widget on a clinic's own website

## R1. One script, a second start (my call)

`FrontDesk.start({business})` in the same `widget.js`: the call code is shared; shops' guide and pages unchanged.
Alternatives: a second script (copied call code); one generic start (churn for shops).

## R2. The same list and limit as shops

A front desk's `sites.yaml` uses spec 024's rules and the admin-only edit; the one call-start count per address
covers both kinds, so a page cannot double its starts by using both.

## The analysis (speckit-analyze)

FR-001 T001, T004; FR-002 T002; FR-003 T002; FR-004 T004; FR-005 T003; FR-006 T002; FR-007 T005; SC-001 T005;
SC-002 T002; SC-003 T006. No gaps, no conflict with the constitution.

## SC-001 in a real browser (T005)

Headless Edge (playwright-core, fake microphone, outside the repository) against the real web app (the JoinApi and
files, a shops folder whose pearl_dental front desk lists `http://localhost:8601`, the suite's fake LiveKit), with
`examples/other-site/clinic.html` (only the server's address filled in) served from two addresses:

- `http://localhost:8601` (listed): the button said "Talk to reception"; the page asked for
  `{"job_id": "front_desk", "choice_id": "pearl_dental"}`; the server's log shows `OPTIONS /api/livekit/join 204`
  then `POST 200`; the page read the pass and went on to connect (the fake LiveKit then ends it: "The call has
  ended.").
- `http://localhost:8602` (not listed): `OPTIONS 403`, no POST reached the server, and the widget said "The assistant
  cannot be reached. Please try again."

## The review (2027-01-02)

One full review: no critical or important findings, "Ready to merge". Of 5 minor points, fixed: messages and
docstrings that said "shop" for any business. Left as they are, the same for shops since spec 024 and not made by this
change: a business whose `sites.yaml` is broken cannot be opened in the panel until the file is fixed on the server
(its entry names the fault); an empty `sites.yaml` is shown as no list in the panel but makes the agent skip the
business; every cross-site start and preflight reads the businesses' folders (fine at this size). The widget now
reads a shop's id once at start (before: at each call), which only matters to a site that changes its options later.
