# Research: decisions for the admin panel

- **Storage: the existing package files** (design, approach A). Chosen over SQLite and outside tools: the agent's
  safety rests on strict checks of these files, which are reused as they are.
- **Password hashing: `hashlib.scrypt`** (standard library; n=2**14, r=8, p=1, 16-byte salt, 64-byte key), stored as
  `scrypt$n$r$p$salt$hash` in base64. Chosen over bcrypt or argon2, which need a new dependency.
- **Sessions: a signed cookie** (HMAC-SHA256, the secret from `ORDER_AGENT_SESSION_SECRET`, at least 32 characters),
  not a server-side table: nothing to store, and a restart keeps sessions. A "password stamp" in the token (an HMAC of
  the stored hash, keyed by the session secret, so the token shows nothing about the hash) signs out other sessions
  when the password changes.
- **Cross-site requests:** the cookie is SameSite=Strict and HttpOnly (Secure when the request came over HTTPS), and
  every change must be `application/json` from our own address: the same origin check `web.py` uses for calls.
- **Sign-in attempts:** five misses for one user name from one address pause that pair for 15 minutes, in memory (a
  restart clears it; one web app process). Per address, so a stranger cannot lock the real owner out. The address is
  the last `X-Forwarded-For` hop only when the request came from the proxy on the same machine.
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

## The security review (2027-01-01)

An independent review of PR #27 found six important problems and seven minor ones. Each was fixed test first (15 new
tests, each seen failing first):

1. The password stamp was a plain hash of the stored hash: now an HMAC keyed by the session secret.
2. One shop file that was not UTF-8 broke every shop: such a file is now a plain error for that shop alone.
3. A shop that failed the job check stopped the agent: each folder shop is now checked on its own and skipped, with
   one log line; the start check covers only the samples.
4. One broken owners file locked every owner out: each file is now read on its own and a broken one is skipped.
5. Anyone could lock the admin out by guessing: the pause is now per user name and address.
6. The slow password check ran on the web app's event loop, so sign-ins could hold up calls: every handler now runs
   in a thread, and at most two sign-ins at once.
7. Minor: a wrong admin user name answered faster (a dummy check now evens it out); a cross-site GET was not refused;
   an id ending in a newline passed the id check (`fullmatch` now); a failed save could leave the menu and policies
   out of step (menu first, rolled back if the policies fail, history only after success); deeply nested JSON
   crashed the handler (now 400); the guide did not say what signing out does; "Saved." vanished when the page was
   drawn again.

After the fixes: the full suite (3544), the jsdom check of the page (15 steps) and the import-boundary check pass.
The layer rules were widened twice, each with the reason beside it: the shops layer may log (as the jobs layer does),
and the thread hand-off uses the standard library (`asyncio`), not a new dependency.

### The re-review (2027-01-01)

The same reviewer checked the fixes: 10 fixed and 3 partly fixed. It also found one important new problem: running
handlers in threads let requests overlap, so parallel saves from one version all "won" (three changes silently lost),
and parallel owner adds lost owners. Fixed test first:

- **One lock for every change to the shops folder** (`ShopStore.lock`): saves, restores, new shops, and the owners'
  writes. It also holds the user name check together with the write, so one name cannot be added twice. The slow
  password hashing happens outside the lock. Tests run 4 saves from one version at once (one wins, three are stale)
  and 4 owner adds at once (all kept).
- **The sign-in queue is capped:** at most 2 sign-ins run and 12 are in hand; any more are answered 429 at once, so a
  flood cannot make the real admin wait behind it.
- **The menu going back after a failed policies write** is now an atomic replace with retries too, and tested.
- `read()` takes the version and the menu from one read; a broken owners file is logged once, not on every request;
  the stamp key (the session secret) is required; history pruning tolerates a file already gone.
- **Accepted, not changed:** there is no limit per user name across many addresses, and the in-memory miss counts are
  not pruned. The one-time passwords are 16 random characters and chosen passwords at least 12, so guessing across
  addresses stays hopeless; a restart clears the counts.

The second re-review found everything fixed, no deadlock, and "ready to merge", with two small points, both fixed
test first: at most 2 sign-ins in hand from one address (so one address cannot fill the queue and turn the admin
away), and the owners' file replaced with the same retries as the menu (on Windows a sign-in reading it blocks it for
a moment), with a plain "try again" if it stays busy.

A third re-review found both fixed and the PR ready to merge, with one last small point, fixed test first: only the
sign-in itself is held to the sign-in limits, so signing out never waits behind a flood.
