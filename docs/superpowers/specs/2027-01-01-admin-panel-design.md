# Design: an admin panel for shops and their menus

**Date:** 2027-01-01. **For:** ai-receptionist (the talk-to-order voice receptionist, spec 015).
**Asked by:** Awais, 2027-01-01: "lets focus on voice receptionist, add backend admin panel its menus so that it can run
for any site", and "yes" to making it a widget. Saif confirmed the reading below ("yes that's it") and asked for the
work to go ahead overnight without questions, so every choice marked **(my call)** is Claude's, for Saif to check.

## Intent

Today the receptionist serves one made-up shop, Demo Pizza, whose menu is a YAML file in the repository. To run for
any business, each business needs its own menu, prices, hours and fees, kept up to date by someone who is not a
developer. The admin panel is where that happens. The widget on the business's own website (spec 015 stage 4) is the
other half; it is the next spec, because a widget is only useful once a shop can exist without a code change.

## Who uses it (my call)

- **A shop owner** signs in and edits their own shop: details, menu, toppings. They never see another shop.
- **The admin** (our team) signs in and creates shops, gives each its owner's sign-in, and can edit any shop.

Chosen over "only our team edits" because a shop cannot wait for us every time a price changes, and over "owners sign
themselves up" because nobody should be able to create a shop on our server without us.

## Goals

1. An admin creates a shop and its owner's sign-in from the browser, with no code change and no restart.
2. An owner changes their menu (items, sizes, prices, toppings) and shop details (hours, fees, minimum order,
   delivery time and areas, payment note) in the browser; the next call uses the change.
3. Nothing the panel saves can break the agent: every save passes the same checks the agent runs at start, or is
   refused with a plain reason.
4. Item ids, which the website's cart receives (spec 015 FR-005), stay the same when names or prices change.

## Non-goals (this spec)

- The widget on other websites: allowed sites, a public call start, limits (spec 022, next).
- Several calls at once (spec 015 stage 5); the one-call limit stays.
- Payments, orders history, analytics, Shopify or WooCommerce (stage 6 ideas).
- Editing the policies (the enforced safety rules); a new shop gets the standard set.
- Kinds of business other than ordering from a menu (clinics and the like need new capabilities).

## Anti-goals

- A save that leaves a shop the agent cannot load.
- One owner reading or changing another shop, or anyone editing without signing in.
- A password or session secret in the repository, a page, a log or an error message.

## Approaches considered

| Approach | What it means | Trade-off |
| --- | --- | --- |
| **A. Shop files (chosen)** | Each shop is a folder of the three files the demo already uses (`vertical.yaml`, the menu, the policies), in a shops folder outside the repository. The panel edits them after the same checks the agent runs. | No database, no new service, no change to the agent: it already reads the folder fresh on every call. Fine for tens of shops on one server; moving to a database later means changing one loader. |
| B. SQLite database | Shops and menus in tables; the agent and web app read the database. | Better for many shops and many editors, but the loaders, checks and tests all change, for no gain at today's size. |
| C. Outside tool (a Google Sheet, a hosted CMS) | Owners edit elsewhere; we import. | Needs accounts and keys outside our control, and breaks "the agent always reads a checked menu". |

**Chosen: A (my call)**, because the agent's safety rests on every menu passing strict checks, and A reuses exactly
those checks with the least new code. The storage is behind one small interface so B can replace it.

## How it works (decided)

- **Where shops live:** a folder set by `ORDER_AGENT_SHOPS_DIR` (default `shops/`, git-ignored). The repository's
  `verticals/` stays as the read-only samples (Demo Pizza). The job registry reads both; ids are unique across them.
- **Saving:** the panel builds the whole package in memory, checks it with the existing loader and by building the
  talk-to-order job (as at start), then writes the files atomically. A save carries the version it started from and
  is refused if the shop changed meanwhile. The previous menu is kept (the last 10 versions) so a bad edit can be undone.
- **Ids:** a new item's id is made from its name once, and never changed by later edits.
- **Sign-in:** the admin's user name and password come from the server's settings (`.env`); an owner's user name and
  a scrypt hash of their password live with their shop (not in the menu files). A new owner gets a one-time password,
  shown once, and can change it. Sessions are a signed, HttpOnly, SameSite=Strict cookie; the signing secret is a
  setting. Without the admin settings the panel says it is not set up and does nothing else.
- **Pages:** `/admin` (sign in), the list of shops, and one page per shop with its details, menu and toppings. Plain
  HTML and JavaScript, like the demo shop page; the server checks everything.
- **Trying it:** each shop's test page (`/shop/<id>`, the existing demo page) works for a new shop at once.

## Left to the builder

Page layout and wording; the exact form of the settings; how history versions are named; how many sign-in attempts
are allowed before a pause; the structure of the JSON the pages send.

## Builder check (2027-01-01): the questions and my answers

An independent builder read this design and asked six questions. Saif was asleep, so each answer is **my call**:

1. **Item ids, ours or the shop's cart's?** The id field is editable, filled in from the name by default, and the panel
   warns that changing a saved id breaks the link with the website's cart. Today's id rule (lowercase letters and
   digits joined by "-") stays: there is no real shop's cart yet, and the agent also matches words in ids. Accepting a
   cart's own SKUs is a question for the widget spec (022) or the first real shop, once we see a real cart's ids.
2. **Who can reach /admin?** The panel's own sign-in is its guard, so owners need no second login: the server's proxy
   login is lifted for `/admin`, `/admin-files` and `/api/admin` only (a deploy step, written in the guide; nothing is
   deployed by this work). So the panel is hardened: the session cookie is HttpOnly, SameSite=Strict, and Secure over
   HTTPS; every change must be a JSON request from our own address (the same origin check the call API uses); five
   wrong passwords pause that user name for 15 minutes; passwords are hashed with scrypt. `/shop/<id>` stays behind the
   proxy login (a public widget is spec 022).
3. **Does one broken shop stop everything?** No, for the shops folder: a package there that does not load, or whose id
   is already taken, is skipped with its reason in the log and shown to the admin in the panel; every other shop keeps
   working. The repository's `verticals/` stays as strict as today (the agent does not start with a broken sample).
4. **Who may change what?** Owners: the shop's name, the menu (sections, items, their other words, descriptions,
   sizes, prices, toppings flag), the toppings, the fees and tax, the minimum order, delivery time and areas, opening
   hours and the payment note. Admin only: the shop id, currency and time zone (set when the shop is made) and the
   policy limits. New shops are never samples.
5. **Policies, a copy or shared?** A copy of the standard set (today's pizza policies, which hold no pizza-only rule)
   is made when a shop is created, so the folder format stays self-contained. Later fixes to the standard set do not
   reach old shops by themselves; that is noted as a known limit.
6. **One owner per shop, or more?** The sign-ins are a list per shop, so the admin can add or remove owner logins; one
   is the usual case.
