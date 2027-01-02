# Quickstart: check a clinic made in the admin panel

1. Tests: `uv run pytest -q --ignore=tests/live` (all pass), and `uv run pytest tests/test_desk_store.py
   tests/test_front_desk_shops.py tests/test_admin_page_js.py -q`.
2. By hand (SC-001): with `ORDER_AGENT_ADMIN_USER`, `ORDER_AGENT_ADMIN_PASSWORD` and a session secret in `.env` and
   `ORDER_AGENT_SHOPS_DIR` pointing at an empty folder, start the web app, open `/admin`, sign in, and make a front desk
   `demo_dentist` (provider word "dentist"). Add an address, a phone, one dentist with Monday hours and a fee, and one
   service; save. Expected: the list shows it with no error.
3. A text-mode call: `uv run python livekit_textsim.py --job front_desk --choice demo_dentist --out <folder>
   --caller-lines "Who are your dentists?|What is the fee?|Thanks, bye."` with the same `ORDER_AGENT_SHOPS_DIR`.
   Expected: the dentist by name and the fee from the panel.
4. Change the fee in the panel, save, and run step 3 again. Expected: the new fee; the old one never said.
