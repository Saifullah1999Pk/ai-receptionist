# Feature Specification: An admin panel for shops and their menus

**Feature Branch**: `021-admin-panel`

**Created**: 2027-01-01

**Status**: Approved to build (Awais 2027-01-01: "add backend admin panel its menus so that it can run for any
site"; Saif: "yes that's it", go ahead overnight). Design and the builder check's answers:
[docs/superpowers/specs/2027-01-01-admin-panel-design.md](../../docs/superpowers/specs/2027-01-01-admin-panel-design.md).

**Input**: today the receptionist serves one made-up shop whose menu is a file in the repository. To run for any
business, each needs its own menu, prices, hours and fees, kept up to date by someone who is not a developer.

## User Scenarios & Testing

### User Story 1 - The admin adds a shop (Priority: P1)

1. **Given** the admin is signed in, **When** they create a shop with an id, a name, a currency and a time zone,
   **Then** it appears in the shop list, with the standard policies and an empty menu to fill in, and no restart.
2. **When** they add an owner sign-in to it, **Then** a one-time password is shown once, and never again.
3. **Given** an id already used by any shop (or a sample), **Then** the shop is not created and the reason is shown.

### User Story 2 - An owner keeps their menu up to date (Priority: P1)

1. **Given** an owner is signed in, **Then** they see only their own shop.
2. **When** they add, change or remove sections, items (name, other words, description, one price or prices by size,
   toppings allowed) and toppings, and save, **Then** the next call to that shop uses the new menu.
3. **When** they change the shop's name, fees and tax, minimum order, delivery time and areas, opening hours or payment
   note and save, **Then** the next call uses them.
4. **Given** a save that the agent could not use (an item with no price, two items with one id, a price of 0),
   **Then** nothing is saved, and the reason is shown in plain words.
5. **Given** the shop changed since the page was opened (another tab, the admin), **Then** the save is refused and the
   owner is asked to reload.
6. **When** they rename an item or change its price, **Then** its id stays the same; a new item's id is made from its
   name, can be edited before it is saved, and a warning says that changing a saved id breaks the website's cart link.
7. **When** they undo, **Then** one of the last 10 saved versions of the menu and details comes back.

### User Story 3 - No one else gets in (Priority: P1)

1. **Given** no one is signed in, **Then** every panel page and action asks for a sign-in, and changes nothing.
2. **Given** an owner, **When** they try another shop's page or action, **Then** they are refused, as if it did not exist.
3. **Given** five wrong passwords for one user name, **Then** that user name is paused for 15 minutes.
4. **Given** the admin's settings are not set on the server, **Then** the panel says it is not set up, and does
   nothing else.

### Edge Cases

- A shop folder that does not load (edited by hand, half written) or whose id is taken: that shop is skipped, with its
  reason in the log and in the admin's list; every other shop keeps working.
- The repository's sample shop (Demo Pizza) is shown read-only; it stays as strict as today.
- A call already running keeps the menu it started with.
- Two saves at once to one shop: one wins, the other is refused as stale; a save is never half written.
- A changed password signs out every other session of that user.

## Requirements

- **FR-001**: Shops are stored as the existing shop packages (the details and menu, the policies, the package file),
  one folder per shop, in a shops folder set on the server, outside the repository.
- **FR-002**: Every save builds the whole package and passes the same checks the agent runs when it starts, before
  anything is written; a failed check writes nothing and says why.
- **FR-003**: A save is written all at once and replaces the old one only when complete.
- **FR-004**: The admin creates shops, adds and removes owner sign-ins, sets the currency, time zone and policy
  limits, and can edit any shop; an owner edits only their own shop's details, menu and toppings.
- **FR-005**: Passwords are stored only as salted, slow hashes; the admin's password comes from the server's
  settings; no password or secret appears in a page, a log, an error or the repository.
- **FR-006**: Sessions are signed, expire, and cannot be read by page scripts or sent by another site; every change
  must come from the panel's own pages.
- **FR-007**: Item and topping ids, once saved, change only when someone edits them; they follow today's id rule.
- **FR-008**: One shop that fails to load never stops another, the web app or the agent.
- **FR-009**: Free only, no new service to run, nothing the agent does changes.

## Success Criteria

- **SC-001**: An admin creates a shop with two items and an owner, the owner changes a price, and a text-mode order to
  that shop (the existing scripted text order) uses the new price, with no restart and no code change.
- **SC-002**: Each failure in User Story 2.4 and 2.5 is refused with a reason, and the shop's files are byte for byte
  unchanged.
- **SC-003**: Each case in User Story 3 is refused.
- **SC-004**: A broken shop folder beside a good one: the good shop's page and calls work, the admin's list names the
  broken one and why.
- **SC-005**: All of the agent's unit tests pass.

## Assumptions

- The server's proxy login is lifted for the panel's addresses only; that is a deploy step for the guide, not done here.
- The standard policies are copied into each new shop; later changes to the standard set do not reach old shops.
- The widget on another website, a public call start and several calls at once are the next specs.
