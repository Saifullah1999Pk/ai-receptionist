# Quickstart: trying the admin panel

No Ollama; offline except step 4 (Gemini's free tier).

1. In `.env`: `ORDER_AGENT_ADMIN_USER`, `ORDER_AGENT_ADMIN_PASSWORD` (12+ characters), `ORDER_AGENT_SESSION_SECRET`
   (32+ characters); optional `ORDER_AGENT_SHOPS_DIR`.
2. Start the web app (`bot.py`) and open `/admin`; sign in as the admin; make a shop; add an owner (note the one-time
   password).
3. Sign in as the owner; add two items; save; change a price; save.
4. `uv run python livekit_textsim.py --job talk_to_order --choice <shop id> --caller-lines "..."`: the order uses the
   new price (SC-001).
5. `uv run pytest -q`: all pass.
