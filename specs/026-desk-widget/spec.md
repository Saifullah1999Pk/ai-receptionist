# Feature Specification: The widget on a clinic's own website

**Feature Branch**: `026-desk-widget`

**Created**: 2027-01-02

**Status**: Draft

**Input**: Awais (2027-01-01): the receptionist "can run for any site"; (2027-01-02) a receptionist for clinics and dentists. Saif (2027-01-02): "yes keep working" after PR #30. The roadmap's next item: the widget for a front desk. Design: [2027-01-02-desk-widget-design.md](../../docs/superpowers/specs/2027-01-02-desk-widget-design.md).

## Summary

A clinic's own website adds a "Talk to reception" button with two script tags, and a caller there talks to that clinic's front desk, as a shop's website already can for orders. Only the websites on the clinic's list may start its calls; the admin keeps the list; one address can start only a few calls in a short time, as for shops.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A clinic's website takes calls (Priority: P1)

A developer at a listed clinic adds the widget following the guide. A caller presses "Talk to reception" and talks to the clinic's front desk: hours, fees, appointments.

**Why this priority**: it is what "run for any site" means for a clinic.

**Independent Test**: a page on another address, written from the guide, loads the widget, starts a front-desk call for its clinic and gets a call pass.

**Acceptance Scenarios**:

1. **Given** `https://clinic.example.com` is on Pearl Dental's list, **When** its page starts a call for Pearl Dental, **Then** our server answers with a call pass the page can read.
2. **Given** the browser's preflight from that site, **Then** our server says yes.
3. **Given** the call is running, **Then** the caller hears the front desk and sees what is said, and the page gets no cart requests.
4. **Given** a shop's page using `TalkToOrder.start`, **Then** it works exactly as before.

---

### User Story 2 - Other websites are refused (Priority: P1)

**Why this priority**: a listed site spends our call minutes; an unlisted one must not.

**Independent Test**: starts from an unlisted address, or for another business, or for a job other than the two, are refused.

**Acceptance Scenarios**:

1. **Given** `https://other.example.com` is on no list, **When** it starts a call for Pearl Dental, **Then** it is refused, and its preflight too.
2. **Given** a site on Pearl Dental's list only, **When** it starts a call for another clinic, or a talk-to-order call for a shop, **Then** it is refused.
3. **Given** a site on a shop's list only, **When** it starts a front-desk call for a clinic, **Then** it is refused.
4. **Given** any other website, **When** it asks for a restaurant call, a help-line call or the admin panel, **Then** it is refused as today.

---

### User Story 3 - The admin keeps a clinic's list (Priority: P2)

**Acceptance Scenarios**:

1. **Given** the admin, **When** they save a front desk's websites in the panel, **Then** the next start from a listed site is allowed, with no restart.
2. **Given** an owner, **Then** they see the list and cannot change it; a sample's list is changed only in the repository.
3. **Given** a wrong address, **Then** nothing is saved and the reason is shown.

### Edge Cases

- A clinic whose `sites.yaml` is broken: treated as any broken file in its folder (skipped and named for the admin).
- The limit on call starts is one count per address for both kinds of call.
- A page that calls both `TalkToOrder.start` and `FrontDesk.start`: the second is ignored (one button per page).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: A front desk has a list of website origins, with the same rules as a shop's (spec 024 FR-001), empty by default.
- **FR-002**: A call start from another website is allowed for the front desk, for a business that exists, when the website's origin is on that business's list; for talk to order as before; every other cross-site start is refused.
- **FR-003**: The preflight is answered yes for an origin on any list, a shop's or a front desk's.
- **FR-004**: The admin can view and change a front desk's list in the panel; an owner can view it; samples' lists cannot be changed there.
- **FR-005**: The widget offers `FrontDesk.start({business})`: a "Talk to reception" button that starts a front-desk call for that business, with no cart; `TalkToOrder.start` is unchanged.
- **FR-006**: The call-start limit (spec 024 FR-008) applies to front-desk starts too, counted with the others.
- **FR-007**: The guide has a front-desk section; a clinic test page is in `examples/other-site/`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: The clinic test page, served from a second address, gets a call pass for its listed clinic, and the same page unlisted is refused (a real browser, driven by a script; recorded in research.md).
- **SC-002**: In the tests, every cross-site start that breaks FR-002 is refused, and every allowed one can be read by the page.
- **SC-003**: Every existing test still passes; shops' widget pages work as before.

## Assumptions

- One call at a time stays; deploying and opening the widget paths on the server are Saif's call.
- The front desk's answers, rules and connectors are unchanged.
