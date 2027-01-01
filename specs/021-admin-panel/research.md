# Research: decisions for the admin panel

- **Storage: the existing package files** (design, approach A). Chosen over SQLite and outside tools: the agent's
  safety rests on strict checks of these files, which are reused as they are.
- **Password hashing: `hashlib.scrypt`** (standard library; n=2**14, r=8, p=1, 16-byte salt, 64-byte key), stored as
  `scrypt$n$r$p$salt$hash` in base64. Chosen over bcrypt or argon2, which need a new dependency.
- **Sessions: a signed cookie** (HMAC-SHA256, the secret from `ORDER_AGENT_SESSION_SECRET`, at least 32 characters),
  not a server-side table: nothing to store, and a restart keeps sessions. A "password stamp" (the first characters of
  the stored hash) in the token signs out other sessions when the password changes.
- **Cross-site requests:** the cookie is SameSite=Strict and HttpOnly (Secure when the request came over HTTPS), and
  every change must be `application/json` from our own address: the same origin check `web.py` uses for calls.
- **Sign-in attempts:** five misses for one user name pause it for 15 minutes, in memory (a restart clears it; one
  web app process).
- **Atomic saves:** write to a temporary file in the same folder, check, then `os.replace` (atomic on Windows and
  Linux). A new shop is built in a temporary folder and renamed into place.
- **Stale saves:** the version is the SHA-256 of the menu file; a save names the version it started from.

## Checks after building (2027-01-01)

- **SC-001 (text mode, Gemini free tier):** a shop made through the store ("Corner Cafe", Green Tea 150, Chai 120),
  then an owner's save changing Chai to 140; `livekit_textsim.py --job talk_to_order --choice corner_cafe
  --caller-lines "Two chai please|That's all|Yes, add it"` with `ORDER_AGENT_SHOPS_DIR` pointing at it: the agent
  said "That's 2 Chai: 280 PKR, plus 100 PKR delivery", and the cart got `chai` x 2. No restart, no code change.
  (`call_dropped`: the scripted lines ran out, as the tool ends every such call.)
- **The page, end to end:** jsdom (a scratch install, not in the repository) drove the real page against the real
  web app: the admin signs in, makes a shop, adds a section and an item, saves (the id `green-tea` made from the
  name), adds an owner (the one-time password shown once), signs out; the owner signs in, changes the price, saves
  (the id kept), sees no admin parts, and cannot open another shop. No script errors.
