# Feature Specification: A clinic in the admin panel

**Feature Branch**: `025-clinic-admin`

**Created**: 2027-01-02

**Status**: Draft

**Input**: Awais (2027-01-01): a backend admin panel "so that it can run for any site"; Awais (2027-01-02): an AI receptionist for clinics and dentists. Saif (2027-01-02): "just keep working until u really need me for something. we already have a roadmap right". The clinic design lists "Editing a clinic in the admin panel: later"; this is that step. Design: [2027-01-02-clinic-admin-design.md](../../docs/superpowers/specs/2027-01-02-clinic-admin-design.md).

## Summary

The admin creates a clinic or a dentist in the admin panel, and its owner keeps its doctors, their hours and fees, its services and its details up to date there. The next call to that business uses the change, with no code change and no restart. Every save passes the agent's own checks or is refused with a plain reason. A business that is broken or not finished is not offered, and never stops the agent or hides the others. A caller's question reaches only that business's own staff.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The admin sets up a new clinic (Priority: P1)

The admin makes a new front-desk business in the panel, fills in its address, phone, a doctor with hours and a service, and gives its owner a sign-in. Callers can then reach it from the call page.

**Why this priority**: it is what "businesses are folders" means for someone who cannot edit files on the server.

**Independent Test**: starting from an empty shops folder, the admin makes a dentist in the panel, adds one dentist and one service, and saves; a call to it (text mode) offers that dentist's free times and says the fee.

**Acceptance Scenarios**:

1. **Given** the admin is signed in, **When** they make a front desk with an id, a name, a currency, a time zone and what its providers are called, **Then** it is listed, marked as not offered yet, with what it still needs.
2. **Given** that new business, **When** the admin adds the address, the phone, a provider with hours and a fee, and a service with that provider, and saves, **Then** it is offered on the call page under the front desk, with no restart.
3. **Given** the business, **When** the admin adds an owner, **Then** the owner can sign in and sees only that business.
4. **Given** an id already used by any shop, clinic or sample, **When** the admin makes a business with it, **Then** it is refused.

---

### User Story 2 - The owner keeps the clinic up to date (Priority: P1)

The owner changes a fee, a doctor's hours, adds a doctor or a service, or removes one, and the next call uses it.

**Why this priority**: a clinic cannot wait for us every time a doctor's hours change.

**Independent Test**: the owner changes a doctor's fee and Monday hours and saves; the next call says the new fee and offers times only in the new hours.

**Acceptance Scenarios**:

1. **Given** a doctor with fee 2000, **When** the owner sets 2500 and saves, **Then** the next call says 2500, and 2000 is never said.
2. **Given** a doctor's Monday hours 10:00-14:00, **When** the owner sets 16:00-20:00, **Then** the next call offers Monday times only between 16:00 and 20:00.
3. **Given** a new doctor added without an id, **When** saved, **Then** an id is made from the name, and later edits of the name keep that id.
4. **Given** a doctor is removed, **When** the owner removes them, **Then** the page warns that their bookings stay in the calendar and must be moved or cancelled there; after the save, no new times are offered with them.
5. **Given** a save that breaks a rule (a service naming no provider, hours like "25:00", a fee of 0, an empty address), **When** saved, **Then** nothing is written and the reason is shown.
6. **Given** the owner opened the business, **When** someone else saved it since, **Then** the owner's save is refused with "reload".
7. **Given** an earlier version in the business's history, **When** the owner brings it back, **Then** it is saved as a new version, and the one it replaced is kept.

---

### User Story 3 - The safety rules stay the admin's (Priority: P2)

Only the admin changes the emergency number and the words that mean an emergency, the currency, the time zone and the call limits.

**Why this priority**: the emergency line is a safety rule checked in code; an owner must not be able to weaken it.

**Independent Test**: an owner's save that changes the emergency words, the emergency number, the currency, the time zone or a limit is refused with nothing written; the admin's same save works.

**Acceptance Scenarios**:

1. **Given** an owner, **When** they save with one emergency word removed, **Then** it is refused: "Only the admin can change the emergency number and words."
2. **Given** the admin, **When** they add an emergency word and save, **Then** the next call treats that word as an emergency.
3. **Given** an owner, **Then** the page shows the emergency settings, the currency, the time zone and the limits without letting them be changed.

---

### User Story 4 - Questions go to the right staff (Priority: P2)

Each business has its own staff WhatsApp number, which its owner sets. A caller's question is sent only to that number.

**Why this priority**: callers' names, numbers and questions must never reach another business.

**Independent Test**: with the server's staff number set, a question to a panel-made business with no number of its own is not sent to the server's number; with its own number, it goes there.

**Acceptance Scenarios**:

1. **Given** a business with its own staff number, **When** a caller's question is passed on, **Then** it goes to that number.
2. **Given** a panel-made business without one, **When** a caller asks for a callback, **Then** nothing is sent to any other number, and the caller is given the business's phone number.
3. **Given** the sample clinic from the repository, **Then** it keeps using the server's staff number as today.
4. **Given** a staff number that is not a Pakistani mobile number, **When** saved, **Then** it is refused with the reason.

---

### User Story 5 - A broken clinic does no harm (Priority: P2)

A business in the shops folder whose files are broken or unfinished is skipped, and the admin sees why.

**Why this priority**: one clinic's files must not stop calls to everyone else.

**Independent Test**: with a broken `practice.yaml` in one business's folder, the agent and web app start, the other businesses are offered, and the admin's list names the broken one with the reason.

**Acceptance Scenarios**:

1. **Given** a business folder with a `practice.yaml` that cannot be read or fails a check, **Then** the agent starts, the business is not offered, and the admin sees the reason.
2. **Given** a front-desk folder in the shops folder, **Then** the shops (menus) side never lists it as a broken shop.
3. **Given** a broken sample in the repository, **Then** the start still stops, as today.

### Edge Cases

- A front-desk business and a shop in the same shops folder: each offered under its own job; ids unique across both and the samples.
- A business with no desk hours: allowed (the agent answers calls at any time; the desk hours only say when staff are in). One range a day for the desk, several for a provider, as the agent reads them.
- A provider with no hours: allowed; no times are offered with them.
- A service whose fee is empty: the provider's fee is used, as today.
- Hours that overlap within a day, or that end before they start: refused when saved, as the agent refuses them at start.
- The page shows where bookings are kept: "Google Calendar" only when the server has a calendar and a key for that id; else "a file on the server".
- A removed doctor with a booking: the agent still finds, cancels and confirms it; moving it is refused.
- Two people save the same business at once: one wins, the other is told to reload.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The admin can make a front-desk business in the panel with an id (the shop id rule), a name, a currency, a time zone and its provider word; it gets the standard front-desk capabilities and policies, an empty owners list, the emergency number 1122 and the standard emergency words.
- **FR-002**: A front-desk business with no address, phone, provider or service is listed with what it still needs and is not offered.
- **FR-003**: An owner or the admin can change a business's name, address, phone, staff WhatsApp number, provider word, desk hours, providers (name, other names, role, fee, hours by weekday, several ranges a day), services (name, minutes, fee or none, providers) and booking rules (notice minutes, days ahead).
- **FR-004**: Only the admin can change the currency, the time zone, the emergency number and words, and the limits; an owner's save that changes any of them is refused with nothing written.
- **FR-005**: Every save is checked as the agent checks a business when it builds its job; a save that fails is refused with a plain reason and nothing is written; a save is all or nothing.
- **FR-006**: A save names the version it started from; a save from an older version is refused with "reload".
- **FR-007**: Provider and service ids given are kept; those not given are made from the name once, unique in the business, and never changed by later edits.
- **FR-008**: The last 10 versions before each save are kept and can be brought back, as a save.
- **FR-009**: The front desk offers the businesses in the shops folder beside the samples, read afresh for every call and every page; one that fails its checks is skipped, logged once and shown to the admin with the reason; a broken sample still stops the start.
- **FR-010**: The shops (menus) side ignores front-desk folders.
- **FR-011**: A caller's question is sent only to the business's own staff number; the server's staff number is used only for the repository's sample businesses; a business with none gives the caller its phone number.
- **FR-012**: The business's page in the panel says where its bookings are kept, without showing any id or key.
- **FR-013**: Owners see only their own business; sample businesses cannot be changed in the panel; the widget websites card is not shown for front desks.

### Key Entities

- **Front-desk business**: a folder in the shops folder with `vertical.yaml` (job front desk), `practice.yaml`, `policies.yaml`, `access.yaml` and `history/`.
- **Practice**: the business's details, providers, services, booking rules, emergency settings and staff number, as the agent reads them.
- **Practice history**: the last 10 practices before each save.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: In a text-mode call, a dentist made in the panel (one dentist, one service) is offered, its free times are those hours, and its fee is said; after the owner changes the fee, the next call says the new fee. No restart, no code change. Recorded in research.md.
- **SC-002**: In the tests, every owner save that changes an admin-only part is refused with nothing written, and every refused save leaves the files byte-for-byte as they were.
- **SC-003**: In the tests, a question from a panel-made business without its own number is never sent to the server's staff number.
- **SC-004**: With one broken business among three in the shops folder, the other two are offered and the agent's start check passes.
- **SC-005**: Every existing test still passes; shops (menus) work in the panel as before.

## Assumptions

- The calendar stays a server setting (`ORDER_AGENT_CALENDARS`); a business without one keeps its bookings in a file on the server, as today.
- Staff numbers are Pakistani mobile numbers, as the agent's WhatsApp sending supports today.
- One call at a time stays.
- Deploying is Saif's call; nothing here deploys.
- Made-up businesses only (the constitution's synthetic data rule); real patients need privacy rules first.
