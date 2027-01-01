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
