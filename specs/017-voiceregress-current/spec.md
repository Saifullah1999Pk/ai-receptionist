# Feature Specification: The current voiceregress release

**Feature Branch**: `017-voiceregress-current`

**Created**: 2026-12-31

**Status**: Draft (scope approved by Saif 2026-12-31: the tidy-up)

**Input**: User description: "Bring ai-receptionist's use of voiceregress up to the current release: the CI voice job
and voice_ci.py on 0.24.0 instead of 0.1.0, Pakistani phone numbers recognised on import, the LiveKit process guarded
against the resampler crash when calls are recorded, and the docs naming the new version."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The voice tests run on the voiceregress of today (Priority: P1)

The approved voice tests replay with the release that has 23 releases of fixes since 0.1.0, so a failure they report is
the agent's and not an old bug of the harness's.

**Why this priority**: the CI was built (spec 016) but pins 0.1.0, which predates most of voiceregress's fixes.

**Independent Test**: run the two approved tests locally with `voice_ci.py` on the fixed agent; both pass.

**Acceptance Scenarios**:

1. **Given** the two approved tests in `voice-tests/`, **When** the voice job (or `voice_ci.py` locally) runs them,
   **Then** it installs voiceregress 0.24.0, pinned by its commit, and both pass on the fixed agent.
2. **Given** no key on GitHub, **When** the voice job runs, **Then** it passes and says nothing was run, as before.

### User Story 2 - A recorded call does not crash its process (Priority: P1)

When calls are recorded for voiceregress, the worker process does not abort as a call starts.

**Why this priority**: LiveKit's resampler sets up a shared table on first use with no lock; two audio streams
starting together can abort the process (voiceregress Milestone 25). The cure is voiceregress's warm-up, run before
anything else in the process's setup.

**Independent Test**: a unit test shows the setup runs the warm-up first when recording is on, and does nothing
different when it is off.

**Acceptance Scenarios**:

1. **Given** call recording is on, **When** a worker process is set up, **Then** voiceregress's warm-up runs before
   the models load.
2. **Given** call recording is off, or voiceregress is not installed, **Then** the setup is as before and the process
   starts.

### User Story 3 - Pakistani numbers are recognised in all their writings (Priority: P2)

Imported calls have the caller's phone number replaced however it was written, since the project names its country.

**Acceptance Scenarios**:

1. **Given** the project's configuration, **When** voiceregress loads it, **Then** it names Pakistan as the region, and
   the rules and approved tests are unchanged.

### Edge Cases

- voiceregress installed but its warm-up fails: the process still starts (the warm-up is a guard, not a requirement).
- An approved test written by 0.1.0: it stays approved under 0.24.0 (checked 2026-12-31).
- Imports from 0.21 also replace names, addresses and emails the agent passed to its tools: the rules match the labels
  (`\[address-`), so they still find their failures.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The voice job and `voice_ci.py` install voiceregress 0.24.0, pinned by its commit.
- **FR-002**: The project's voiceregress configuration names Pakistan as its region.
- **FR-003**: With call recording on, the worker process's setup runs voiceregress's warm-up first; a failure of it, or
  voiceregress missing, never stops the process.
- **FR-004**: Every place that names the voiceregress version names the new one: the README's local run command and
  the CI plan (016).
- **FR-005**: Unchanged: no key on GitHub (the voice job runs nothing there); the required-check setting is Saif's.

## Success Criteria *(mandatory)*

- **SC-001**: The unit suite passes, on the developer's machine and on GitHub.
- **SC-002**: Both approved voice tests pass on the fixed agent with the new release (one live run each).
- **SC-003**: The configuration loads under the new release with its six rules.

## Assumptions

- Saif's Gemini key, used locally only, has usage left for two replays.
- The server still runs its old branch; redeploying is not part of this (needs Saif's OK).
- Analyze (2026-12-31): `voice-tests/README.md` and spec 016's spec name no version; the README and 016's plan do.
