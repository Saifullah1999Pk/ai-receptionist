# Feature Specification: The talk-to-order widget on other websites

**Feature Branch**: `024-widget-other-sites`

**Created**: 2027-01-02

**Status**: Draft

**Input**: Awais (2027-01-01): "ad backend admin panel its menus so that it can run for any site"; Saif: "should I focus on making it a widget", Awais: "yes". Spec 015's roadmap, stage 4 ([widget.md](../015-talk-to-order/widget.md)): "Allowed-sites list, limits on starting calls, integration guide, test page"; done when "a page on a different address works using only the guide, and a site not on the list is refused." Design: [2027-01-02-widget-other-sites-design.md](../../docs/superpowers/specs/2027-01-02-widget-other-sites-design.md).

## Summary

A shop's own website, at its own address, adds our talk-to-order widget with two script tags and takes voice orders into its own cart. Only the websites on the shop's list may start calls for that shop; the admin keeps the list in the admin panel. One address can start only a few calls in a short time. A guide tells a site's developer everything they need, and a test page on another address proves it.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A shop's website takes voice orders (Priority: P1)

A developer at a listed shop adds the widget to the shop's site, following only the guide. A customer there presses "Talk to order", speaks, and the order reaches the site's own cart.

**Why this priority**: it is what "run for any site" means.

**Independent Test**: a page served from another address, written from the guide, loads the widget from our server, starts a call for its shop and receives the order.

**Acceptance Scenarios**:

1. **Given** `https://pizza.example.com` is on Demo Pizza's list, **When** its page starts a call for Demo Pizza, **Then** our server answers with a call pass, in a way the browser lets the page read.
2. **Given** the page asks first whether it may (the browser's preflight), **Then** our server says yes for a listed site.
3. **Given** the page loads the widget and the voice-call library from our server, **Then** the browser lets it (both are public files).
4. **Given** the call is running, **When** the customer agrees to the order, **Then** the page's cart gets it, as on our own demo page.

---

### User Story 2 - Other websites are refused (Priority: P1)

A website not on a shop's list tries to start calls for that shop, and is refused.

**Why this priority**: a listed site spends our call minutes; an unlisted one must not.

**Independent Test**: a start from an unlisted address is refused; so is a start from a listed address for a shop whose list it is not on, and any cross-site start of any other kind of call.

**Acceptance Scenarios**:

1. **Given** `https://other.example.com` is on no list, **When** it starts a call for Demo Pizza, **Then** it is refused, and its preflight is refused too.
2. **Given** `https://pizza.example.com` is on Demo Pizza's list only, **When** it starts a call for another shop, **Then** it is refused.
3. **Given** any other website, **When** it asks for a phone call, a help-line call, a clinic call, or anything in the admin panel, **Then** it is refused as today.
4. **Given** a shop with an empty list (the default), **Then** it works only on our own pages.

---

### User Story 3 - The admin keeps each shop's list (Priority: P2)

The admin adds and removes a shop's websites in the admin panel. The shop's owner sees the list but cannot change it.

**Why this priority**: without it the list is edited by hand on the server.

**Independent Test**: the admin saves a list; the next call start from a newly listed site is allowed without a restart, and one from a removed site is refused; an owner's attempt to change it is refused.

**Acceptance Scenarios**:

1. **Given** the admin enters `https://pizza.example.com`, **When** they save, **Then** it is on the list, and the next start from it is allowed.
2. **Given** an address that is not a website origin (a path, `http://` other than localhost, a typo), **When** the admin saves, **Then** nothing is saved and the reason is shown.
3. **Given** an owner signed in to their shop, **Then** they see the list and cannot change it.
4. **Given** a sample shop from the repository, **Then** its list cannot be changed in the panel.

---

### User Story 4 - Limits on starting calls (Priority: P2)

One address can start at most a few calls in a short time, so a page or a script cannot use up the one call slot or our model quota.

**Why this priority**: the list stops other websites, not scripts; the limit holds back scripts.

**Independent Test**: from one address, the sixth call start within 10 minutes is refused with a plain message; another address can still start one; after the window passes, the first can again.

**Acceptance Scenarios**:

1. **Given** an address started 5 calls in the last 10 minutes, **When** it starts another, **Then** it is refused with "Too many calls from here just now: please try again in a few minutes.", and the widget shows that.
2. **Given** a call start that was refused or found the line busy, **Then** it does not count.
3. **Given** the server sits behind our proxy, **Then** the address is the caller's, as for the admin sign-in.

### Edge Cases

- The same site with and without a trailing slash, or in capitals: the same origin.
- A listed `http://localhost:8000` for testing: allowed; `http://` anything else is refused when saved.
- A request with no Origin (not from a page): treated as today (our own pages and tools).
- A start from a listed site while the line is busy: "busy", readable by the page.
- A broken `sites.yaml` in a shop folder: treated like any broken file in that shop (the shop is skipped and named for the admin; a broken sample stops the start).
- Someone forges the Origin outside a browser: the list does not stop it; the limit does. Written in the guide.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Each shop has a list of website origins (scheme, host and optional port), empty by default; `https://` only, plus `http://localhost` and `http://127.0.0.1` for testing; at most 20.
- **FR-002**: A call start from another website is allowed only for talk to order, for a shop that exists, when the website's origin is on that shop's list; the answer then carries the headers that let that website read it.
- **FR-003**: A browser's preflight for starting a call is answered yes only for an origin on some shop's list; the start itself makes the full check.
- **FR-004**: Every other request from another website is refused as today (phone calls, other jobs, the admin panel, internal routes, ending a phone call).
- **FR-005**: The widget and the voice-call library are served so any website may load them; they hold no secret.
- **FR-006**: The admin can view and change a shop's list in the admin panel; an owner can view it; sample shops' lists cannot be changed there. A wrong address is refused with the reason, and nothing is saved.
- **FR-007**: A change to a list takes effect on the next call start, with no restart.
- **FR-008**: One address may start at most N calls from the call page or a widget (phone calls, our own tool behind the login, are not counted) in any 10 minutes (N from the settings, 5 by default); over it, the start is refused with a plain message. Refused or busy starts do not count. Behind our own proxy the address is the caller's.
- **FR-009**: A guide for a site's developers covers: what to ask us for, the two script tags, `onOrder` and `cartItems`, HTTPS and the microphone, what "busy" and "too many calls" mean, testing on localhost, and that the list is not protection against scripts.
- **FR-010**: A test page for another address, written only from the guide, is in the repository with its own small cart.

### Key Entities

- **Allowed sites**: a shop's list of website origins, kept in the shop's folder.
- **Call start count**: per address, the times calls started in the last 10 minutes, in memory.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A page served from a second address, following only the guide, gets a call pass for its listed shop; the same page unlisted is refused (checked in a real browser, driven by a script; recorded in research.md, as the check needs a browser the test suite does not have).
- **SC-002**: In the tests, every cross-site start that breaks FR-002 or FR-004 is refused, and every allowed one can be read by the page.
- **SC-003**: From one address, exactly 5 call starts succeed in 10 minutes and the 6th is refused; another address is not affected.
- **SC-004**: An admin's list change is used by the very next call start.
- **SC-005**: Every existing test still passes; our own pages work as before.

## Assumptions

- One call at a time stays (README); a second caller hears "busy", written in the guide.
- Deploying (the server and its proxy) is Saif's call; nothing here deploys.
- The licence and the privacy notice for giving the widget to others are stage 5 (widget.md), not this spec.
- The count is in memory: a restart clears it.
