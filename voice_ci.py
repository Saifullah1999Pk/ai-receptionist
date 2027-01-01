"""CI's voice job (spec 016): replay the approved voiceregress tests in voice-tests/ (order_agent/evaltools/voice_ci.py).

    uv run --with "voiceregress @ git+https://github.com/Saifullah1999Pk/voiceregress@c578c5c4e649835ac834f3f101f55b65bc535c36" python voice_ci.py

(v0.25.0, pinned by its commit: .github/workflows/ci.yml)
"""

from __future__ import annotations

import sys

from order_agent.evaltools.voice_ci import main

if __name__ == "__main__":
    sys.exit(main())
