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
