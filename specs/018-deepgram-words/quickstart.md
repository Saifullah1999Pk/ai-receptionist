# Quickstart: checking the change

No Ollama. Uses LiveKit's free gateway credit and Gemini's free tier.

1. Unit tests: `uv run pytest -q` (all pass).
2. Audio tests (scratch project with the two calls' tests; their clips are call audio and stay out of the repository):
   `uv run --no-sync voiceregress run --repeat 5 --interval 8` with this branch installed: both pass 5 of 5.
3. The two scripted calls again (test web app and test agent with `ORDER_AGENT_LIVEKIT_NAME=order-agent-test`, as in
   the README's voiceregress section): no tool result refuses a price said in words as not said (`voiceregress show`
   lists the tool results).
