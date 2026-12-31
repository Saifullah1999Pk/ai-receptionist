"""CI's voice job (spec 016): replay the approved voiceregress tests in voice-tests/ (order_agent/evaltools/voice_ci.py).

    uv run --with "voiceregress @ git+https://github.com/Saifullah1999Pk/voiceregress@d390a55af1a12046d1a3282a2117c61441c30e38" python voice_ci.py

(v0.24.0, pinned by its commit: .github/workflows/ci.yml)
"""

from __future__ import annotations

import sys

from order_agent.evaltools.voice_ci import main

if __name__ == "__main__":
    sys.exit(main())
