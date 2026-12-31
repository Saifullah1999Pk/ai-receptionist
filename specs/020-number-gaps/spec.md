# Feature Specification: The number gaps left by specs 018 and 019

**Feature Branch**: `020-number-gaps`

**Created**: 2027-01-01

**Status**: Approved by Saif 2027-01-01 ("let's fix all gaps then?").

**Input**: the known gaps that specs 018 and 019 and their reviews recorded, each a line the agent's checks read
differently from what was meant.

## User Scenarios & Testing

### User Story 1 - A fee said is never "no fee" (Priority: P1)

1. **Given** "No delivery fee, it's 150." (or "it is 150", "that's 150"), **Then** the delivery fee is not none.
2. **Given** "No, delivery charges, 1,50,000." (a lakh in Pakistani grouping), **Then** it is not none, and the amount
   is read as 150,000.
3. **Given** a line with its punctuation lost, "No delivery charges, 150 no tax no minimum", **Then** the delivery fee is
   not none; tax and minimum are none.
4. **Given** "No tax, 1500 no minimum." (the same shape, the amount unclear), **Then** tax is not none either: the agent
   asks rather than record 0.
5. "No delivery fee, it's 45 minutes.", "No delivery fee, it's free." and "No delivery fee, 5,10,15 minutes" stay no
   fee.
6. **Given** "No tax, that's 1950." (perhaps the total), **Then** tax is not none: the agent asks (FR-003; the review).

### User Story 2 - Prices and times read as meant (Priority: P2)

1. **Given** "1,50,000", "Rs 2,50,000", "12,50,000", **Then** they are read as 150,000, 250,000 and 1,250,000, as
   "150000" is, beside today's readings ("20,50,100" may still be a list); "1,000" and "150, 250" read as today. "One and a half thousand" and "two and a half lakh" are read
   as 1500 and 250,000 (found while fixing User Story 2.3: the number reader read only 1 and 1000); "one and a half"
   alone is not a new amount.
2. **Given** "We deliver at nine fifty rupees extra.", **Then** 21:50 is not taken as a delivery time the restaurant
   said; "by nine fifty" and "by nine thirty Rs 150 delivery fee" still are.
3. **Given** "One fifteen." or "One and a half thousand." after an order of two, **Then** it is not taken as the
   price of one item (the agent asks "for one, or for the whole order?"); "One chicken biryani is one fifteen." still is.

### User Story 3 - A clear yes (Priority: P3)

1. **Given** "Yes, hundred percent.", "Yes, a hundred percent." or "Yes, 100%." to the read-back, **Then** it is a
   clear yes; "Yes, a hundred." and "Yes, 100." are still not.

## Requirements

- **FR-001**: Each scenario above holds, in figures and in words where both exist (spec 018).
- **FR-002**: Every reading not named above stays as it is.
- **FR-003**: Where a line cannot be told apart from a fee said, the agent asks rather than record 0 (User Story 1.4).

## Success Criteria

- **SC-001**: Every line in the scenarios gives the stated reading.
- **SC-002**: All of the agent's unit tests pass.

## Assumptions

- Left on purpose: voiceregress's audio tests judge Deepgram's own text, before the agent reads dollar amounts as
  rupees; with words (spec 018) that reading changes nothing.
