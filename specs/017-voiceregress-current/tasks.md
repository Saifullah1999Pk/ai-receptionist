# Tasks: The current voiceregress release

**Input**: `specs/017-voiceregress-current/` (spec.md, plan.md). Tests come first where code changes (constitution III).

## Phase 1: User Story 2 - A recorded call does not crash its process (P1)

**Goal**: with recording on, the worker's setup runs voiceregress's warm-up before the speech models load; it never
stops the process. **Independent test**: the unit tests below, with voiceregress faked.

- [x] T001 [US2] Tests first in `tests/test_livekit_call_recorder.py`: `warm_up_for_recording` runs voiceregress's
  `warm_up` with the process when `record_calls` is set; does nothing when it is not; logs and returns when voiceregress
  is missing, has no `warm_up`, or `warm_up` raises. In `tests/test_livekit_server.py`: `prewarm` calls it before
  `load_speech_models`. See them fail.
- [x] T002 [US2] `warm_up_for_recording(proc, settings)` in `order_agent/heads/livekit/call_recorder.py`; `prewarm` in
  `order_agent/heads/livekit/server.py` calls it right after `load_settings()`. See the tests pass.

## Phase 2: User Story 1 - The voice tests run on the voiceregress of today (P1)

**Goal**: the voice job and `voice_ci.py` use 0.24.0. **Independent test**: both approved tests pass locally with
`voice_ci.py` (one live run each, Saif's Gemini key, locally only).

- [x] T003 [US1] `.github/workflows/ci.yml` (both `VOICEREGRESS` lines and the comment) and `voice_ci.py`'s usage line:
  the 0.24.0 commit `d390a55af1a12046d1a3282a2117c61441c30e38`.
- [x] T004 [US1] Run the two approved tests locally with `voice_ci.py` on the fixed agent; record the result here and in
  the PR. (2026-12-31, voiceregress 0.24.0: both PASS, 1/1 each, gemini-3.5-flash-lite.)

## Phase 3: User Story 3 - Pakistani numbers in all their writings (P2)

- [x] T005 [P] [US3] `voiceregress.yaml`: `redact: {region: PK}`; check that 0.24.0 loads it with its six rules.

## Phase 4: Polish

- [x] T006 [P] `README.md`'s local run command and `specs/016-ci/plan.md` name 0.24.0 (016 says why it moved).
- [x] T007 The full unit suite; push, open the PR, read CI; review, fixes. (Review: 0 critical, 0 important, 5 minor:
  tests with a clip of any mode left out of CI; the warm-up's import and prewarm's arguments pinned by tests; a stale
  016 line. Not done, out of scope: a warm-up for agents that do not record, though the race is LiveKit's.)

## Dependencies

T001 before T002. T003 before T004. T005 and T006 are independent. T007 last. MVP: Phases 1 and 2.
