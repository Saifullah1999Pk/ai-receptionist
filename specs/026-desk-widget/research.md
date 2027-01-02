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
