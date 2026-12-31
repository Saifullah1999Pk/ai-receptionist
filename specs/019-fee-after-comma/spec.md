# Feature Specification: An amount after a comma is the fee's

**Feature Branch**: `019-fee-after-comma`

**Created**: 2027-01-01

**Status**: Approved by Saif 2027-01-01 (merge PR #23, then fix this and the call script on a fresh branch).

**Input**: found by spec 018's review, older than it, the same in figures and in words. "No, delivery charges, 150."
counts as "no delivery fee", so a fee of 0 would be accepted although the restaurant said 150. The comma after "no ...
fee" ends the check before it reaches the amount. The comma ends it on purpose: in "No tax, delivery fee 150" the 150 is
the delivery fee's, and the tax is none. Also: the script that makes test calls for voiceregress asks for delivery by
23:59, which the web app refuses as too soon after about 23:15.

## User Scenarios & Testing

### User Story 1 - A fee said after a comma is that fee (Priority: P1)

1. **Given** the restaurant says "No, delivery charges, 150." (or "one fifty", or "150 rupees"), **Then** the delivery
   fee is not recorded as none: a fee of 0 is refused, 150 is accepted.
2. The same for tax ("No, tax, 250.") and the minimum order ("No, minimum order, 1000.").
3. **Given** a time after the comma ("No delivery fee, 45 minutes."), **Then** the delivery fee is none, as today.
4. **Given** another fee named after the comma ("No tax, delivery fee 150.", "No delivery fee, minimum order 1000."),
   **Then** the first is none, as today.

### User Story 2 - Test calls at any hour (Priority: P2)

1. **Given** the call script is run late in the evening, **Then** it asks for a delivery time the web app accepts: two
   hours from now, past midnight if need be.

### Edge Cases

- A quantity after the comma ("No delivery fee, two biryani."): small numbers do not cancel a "none", as today.
- More words after the amount ("No, delivery charges, 150, total 2250."): the amount right after the comma is still the
  fee's.

## Requirements

- **FR-001**: An amount that is all of what comes right after the comma, before the next punctuation or fee word, is
  the amount of the "no ..." before it, unless it is a time.
- **FR-002**: Everything that is none today for another reason stays none; this only removes wrong "none" readings.
- **FR-003**: In figures and in words alike (spec 018).
- **FR-004**: The call script asks for delivery two hours from the moment it runs.

## Success Criteria

- **SC-001**: Each line in User Story 1 gives the stated reading, in figures and in words.
- **SC-002**: The call script's delivery time is accepted by the web app at 23:44 (two hours later: 01:44) and at 18:00
  (20:00).
- **SC-003**: All of the agent's unit tests pass.

## Assumptions

- Only the check of what the restaurant says is none changes; the price checks are unchanged.
- The test web app accepts a delivery time past midnight (it suggested "00:30 or later" when it refused 23:59).
