# Feature Specification: Prices heard as words

**Feature Branch**: `018-deepgram-words` (018: spec 017 is on the open pull request #22)

**Created**: 2027-01-01

**Status**: Approved by Saif 2027-01-01 (the recommended fix: "yes"; no Ollama).

**Input**: three scripted calls recorded for voiceregress on 2026-12-31. With Deepgram (spec 013) the agent heard spoken
prices as figures its own number reading cannot use: "chicken tikka for six hundred and fifty" became "for 6 150" (read
as 6, 60 and 150), so the price check refused 650 and the agent gave up the order ("I can't get clear prices"); "Delivery
is one fifty" became "Delivery is 1 50" (read as 1 and 50), refused, and the restaurant had to say it again. The agent's
number reading reads the words right ("one fifty" 150, "six hundred and fifty" 650, "fourteen fifty" 1450). Asked for
the words as said, Deepgram wrote both lines right in every replay.

## User Scenarios & Testing

### User Story 1 - A price said in words is the price heard (Priority: P1)

1. **Given** a restaurant that says a price in words ("six hundred and fifty", "one fifty", "fourteen fifty"), **When**
   Deepgram hears it, **Then** the agent's price check finds that price in what was heard, and the order can go on.
2. **Given** a larger price ("one thousand", "two thousand six hundred and twenty"), **Then** it is heard as that
   amount, as today.

### User Story 2 - The fix is shown, not assumed (Priority: P1)

1. **Given** audio tests made from the two calls' mishearings, **When** they are replayed after the change, **Then**
   both pass, over repeated runs. (Before it, the calls themselves are the evidence: what the agent heard there.)
2. **Given** the two scripted calls made again after the change, **Then** neither price is refused for being heard
   wrong.

### Edge Cases

- A price Deepgram writes as dollars ("$1.50"): the agent already reads it as rupees (spec 013); words leave nothing
  to fix.
- A time ("by ten thirty"), a quantity ("two naan"), a phone number or an address said aloud: heard as words, read as
  today by whatever reads them.
- Punctuation: sentences still end where they end, as the agent's checks split lines by sentence.
- The call falls back to Whisper (spec 013): unchanged.
- A mishearing that happened on the live call but not in a replay of its recording (the "six hundred and fifty" one):
  its test passes before and after; it shows the change breaks nothing, not that it fixed the call.

## Requirements

- **FR-001**: Deepgram is asked for the words as said: no formatting of numbers, amounts or currencies. Punctuation is
  kept.
- **FR-002**: Every other setting of the call's recogniser stays as it is (model, English, the job's key terms, the
  Whisper fallback).
- **FR-003**: The replay target builds the recogniser the call uses, so voiceregress tests judge the same settings.
- **FR-004**: Free only: LiveKit's free gateway credit and Gemini's free tier; no Ollama.
- **FR-005**: No call audio, `.env`, recordings or reports are added to the repository; the audio tests stay out of it.
- **FR-006**: The agent's checks of what the restaurant says treat an amount said in words as they treat it in
  figures. Found while checking (T002): a "no" followed only by a delivery time ("No. Forty five minutes.") must still
  answer the question, and an amount between a "no" and the fee ("No, one fifty delivery fee.") must not count as
  "no delivery fee" (or no tax, or no minimum order).

## Success Criteria

- **SC-001**: The audio test of "Delivery is one fifty" passes after the change in 5 of 5 replays. (Before
  it, the call heard "1 50", and 3 of 3 replays "$1.50": the test judges Deepgram's own text, which the agent would
  have read as 150 there, so those replays are not counted as the bug.)
- **SC-002**: The audio test of "chicken tikka for six hundred and fifty" passes after the change in 5 of 5.
- **SC-003**: In the two scripted calls, made again after the change, no tool result refuses a price the restaurant
  said in words for not having been said (the agent's "has not said" refusal).
- **SC-004**: All of the agent's unit tests pass.

## Assumptions

- The audio tests are made from scripted calls whose restaurant lines are fixed text spoken by Kokoro, so what was said
  is known without listening. They were approved in a scratch project only, and stay there.
- The replay target gives voiceregress the recogniser before the agent's own reading of dollar amounts as rupees, so an
  audio test judges Deepgram's own text. With words that reading changes nothing.
- Switching to another provider (AssemblyAI and Speechmatics also heard both lines right, but write "600 rupees" as
  "₹600"), the Pipecat head and Whisper are out of scope.
