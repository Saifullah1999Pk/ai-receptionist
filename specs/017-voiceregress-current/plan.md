# Implementation Plan: The current voiceregress release

**Branch**: `017-voiceregress-current` | **Date**: 2026-12-31 | **Spec**: `specs/017-voiceregress-current/spec.md`

**Architecture:** no new parts. The pinned voiceregress commit moves from 0.1.0 (`f2d63c2`) to 0.24.0
(`d390a55af1a12046d1a3282a2117c61441c30e38`) where it is named: the CI workflow's voice job and `voice_ci.py`'s usage
line. `voiceregress.yaml` gains `redact: {region: PK}`. The recorder hook (`order_agent/heads/livekit/call_recorder.py`)
gains `warm_up_for_recording(proc, settings)`: with `settings.record_calls` set, it imports voiceregress's LiveKit
`warm_up` and runs it; voiceregress missing or the warm-up failing is logged and the process goes on. The worker's
`prewarm` calls it right after the settings load, before the speech models.
**Constitution check:** passes. I: the hook stays in the LiveKit head, as the recorder does. III: the warm-up hook is
test-first and its tests need no network (voiceregress faked). IV: CI's decision table is unchanged (exit 2 is not a
failure). V: no key on GitHub, nothing secret committed; voiceregress stays an optional install.

## Technical Context

Python 3.12 (`.python-version`); uv; LiveKit agents 1.9.1 and Pipecat 1.17 as locked; voiceregress 0.24.0 installed
next to the project only where used (`uv run --with`), never a dependency. Checked 2026-12-31: 0.24.0 installs beside
the lock and loads `voiceregress.yaml` (6 rules); both approved tests stay approved under it.

## Files and interfaces

| File | Holds |
| --- | --- |
| `.github/workflows/ci.yml` | voice job: `VOICEREGRESS` pinned to the 0.24.0 commit (two places) and its comment |
| `voice_ci.py` | its usage line names the 0.24.0 commit |
| `voiceregress.yaml` | `redact.region: PK` |
| `order_agent/heads/livekit/call_recorder.py` | `warm_up_for_recording(proc: Any, settings: Settings) -> None` |
| `order_agent/heads/livekit/server.py` | `prewarm` calls it after `load_settings()`, before `load_speech_models` |
| `tests/test_livekit_server.py` (or the recorder's tests) | the hook runs first with recording on; nothing with it off; voiceregress missing or failing never stops `prewarm` |
| `README.md` (the local run command), `specs/016-ci/plan.md` | the version named |

## Review focus

1. `prewarm` never fails because of voiceregress (missing, an old one with no `warm_up`, one that raises).
2. The warm-up runs before the models load, so no audio stream exists yet.
3. Every place that names the voiceregress version is changed, and the commit is 0.24.0's.
4. The rules still find their failures on imports that now also replace names and addresses (labels).
