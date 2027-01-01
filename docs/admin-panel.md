# The admin panel

The admin panel ([spec 021](../specs/021-admin-panel/spec.md)) is where shops for talk to order are made and their
menus kept up to date. It is part of the web app (`bot.py`), at `/admin`.

## Setting it up

1. Add to `.env` (never to the repository):
   ```
   ORDER_AGENT_ADMIN_USER=admin
   ORDER_AGENT_ADMIN_PASSWORD=<at least 12 characters>
   ORDER_AGENT_SESSION_SECRET=<at least 32 random characters>
   ORDER_AGENT_SHOPS_DIR=shops            # optional; outside the repository on a server
   ```
   `python -c "import secrets; print(secrets.token_urlsafe(32))"` makes a good secret.
2. Restart the web app and the agent (both read the shops folder).
3. Open `/admin` and sign in as the admin.

On a server behind a login proxy, leave `/admin`, `/admin-files/` and `/api/admin/` outside the proxy's login and
serve the site over HTTPS: the panel signs people in itself, and its cookie is marked Secure when the proxy says the
request came over HTTPS (`X-Forwarded-Proto: https`). For Caddy, for example, a `handle` block for those three paths
before the `basic_auth` one.

## Making a shop

- **New shop:** an id (lowercase letters, digits and `_`; it cannot change later), a name, the currency (PKR) and the
  time zone (Asia/Karachi). The shop gets the standard policies (`standard/policies.yaml`) and a menu with no items:
  it is offered to calls after its first save with an item.
- **Owners' sign-ins:** add a user name; the panel shows a one-time password once. Give it to the owner; they can
  change it under "Change password". Remove a sign-in to end its sessions at once.

## Keeping a menu up to date

An owner sees only their own shop. They can change its name, delivery fee and tax, minimum order, delivery time and
areas, opening hours and payment note, and its sections, items and toppings. The currency, time zone and the policy
limits are the admin's.

- **Ids:** a new item's id is made from its name when left empty. The website's cart knows items by their ids, so
  change a saved id only together with the website.
- **Checks:** a save that the agent could not use (an item with no price, a price of 0, one id used twice, a section
  with no items) is refused with the reason, and nothing is written.
- **Two tabs:** if the shop changed since the page was opened, a save is refused: reload, then change it again.
- **Undo:** the last 10 versions are kept; "Bring back" restores one (and keeps the one it replaces).

## Websites that may use the widget

A shop's own website can start talk-to-order calls with the widget ([docs/widget.md](widget.md)) only if its address
is on the shop's list: **only the admin changes the list**, under "Websites that may use the widget" at the foot of the
shop; the owner sees it. One address per line, as the browser shows it (`https://shop.example.com`; `http://` only for
`localhost`, for testing; no path). The next call uses a change. An empty list means the widget works only on our own
pages. A sample shop's list is changed only in the repository (`sites.yaml` in its folder).

## Good to know

- A call already running keeps the menu it started with; the next call uses the new one.
- A shop folder edited by hand that no longer loads is skipped and named in the admin's list; the others keep working.
- Back up the shops folder as you would a database: it holds the menus and the owners' password hashes.
- Five wrong passwords pause a user name for 15 minutes, for the address they came from (others can still sign in).
- "Too many sign-ins just now" means many sign-ins arrived at once (each is checked slowly on purpose): wait a
  minute and try again.
- Signing out removes the cookie from the browser, but a copied cookie stays valid until it expires (12 hours): sessions
  are not stored on the server. Changing the password, removing an owner or changing `ORDER_AGENT_SESSION_SECRET`
  ends every session at once.
- Later changes to `standard/policies.yaml` do not reach shops made before them.
