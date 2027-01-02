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
