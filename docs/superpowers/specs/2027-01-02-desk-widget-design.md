# The widget on a clinic's own website: design (short)

Written 2027-01-02 after PR #30 (a clinic in the admin panel) merged; Saif: "yes keep working". The next item on the
roadmap (README "More of the front desk": "the widget for a front desk"; spec 025's non-goal "later"). Spec 026.
Items marked "my call" are mine, for Saif to check.

## Intent

Awais asked for a receptionist that "can run for any site" (2027-01-01) and for clinics and dentists (2027-01-02).
Today a shop's own website can carry the talk-to-order widget (spec 024), but a clinic's cannot: callers reach a
clinic only from our own call page. This lets a clinic's website add a "Talk to reception" button that starts a
front-desk call for that clinic, on the same rules as the shops: only the websites on its list, a few call starts per
address.

## Goals, non-goals

- A clinic's website adds the widget with two script tags and a business id; a caller talks to its front desk.
- Only websites on the business's list may start its calls; the admin keeps the list, as for shops.
- Non-goals: a phone number, several calls at once, changes to what the front desk says or does, a new look for the
  widget.

## Approaches

| Approach | Trade-off |
|---|---|
| **A. The same `widget.js`, a second start: `FrontDesk.start({business})` (chosen, my call)** | One file to serve, cache and keep right; the call code (joining, the microphone, the transcript, ending) is shared; shops' pages are unchanged. |
| B. A separate `desk-widget.js` | Copies the call code, which is where the widget's bugs were. |
| C. One generic `Receptionist.start({job, choice})`, `TalkToOrder` kept as a name for it | Tidier name, but changes the guide shops already follow, for no gain now. |

## Decided

- **Sites for front desks:** a business's folder may hold `sites.yaml`, read and checked as for shops (the same
  model); the admin sets it in the panel ("Websites that may use the widget", now shown for front desks too); owners
  see it.
- **The cross-site call start** (`POST /api/livekit/join` from another address) is allowed for talk to order and for
  the front desk, each with its own business's list; everything else stays refused. The preflight allows an origin on
  any list of either kind. The call-start limit is the same, shared.
- **The widget:** `FrontDesk.start({business, mount?})`: the button says "Talk to reception", the panel's title is
  the same, and the call has no cart (no RPC handlers, no data). `TalkToOrder.start` is unchanged. One start per page.
- **Docs:** docs/widget.md gets a front-desk section; examples/other-site/ gets a clinic page.
- **Checks:** tests as spec 024's; the real-browser check (Edge, another address, the fake LiveKit) for a listed and
  an unlisted clinic site.

Left to the builder: names inside the code; the wording of messages, as long as they match the shops' ones.
