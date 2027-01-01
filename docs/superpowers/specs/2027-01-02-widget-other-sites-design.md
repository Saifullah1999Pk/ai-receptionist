# The widget on other websites: design

Drafted 2027-01-01 while Saif was away; taken up 2027-01-02 after PR #27 (the admin panel) and PR #28 merged, when
Saif said "keep working". It is spec 024 (numbers 022 and 023 were taken while it waited). Items marked "my call" are
mine, for Saif to check while reading.

## Intent

Awais (2027-01-01): "ad backend admin panel its menus so that it can run for any site". Saif asked "should I focus on
making it a widget"; Awais said "yes". Spec 021 gives every shop its own menu, edited in the admin panel. This step
lets a shop's **own website** (another address, not our server) add the talk-to-order widget and take voice orders
into its own cart.

This is stage 4 of spec 015's roadmap (ai-receptionist specs/015-talk-to-order/widget.md): "Allowed-sites list,
limits on starting calls, integration guide, test page". **Done when:** "A page on a different address works using
only the guide, and a site not on the list is refused."

## Goals

- A page on another address loads `widget.js` from our server, starts a call for its shop, and gets the order through
  `onOrder`.
- Only the sites on a shop's list can start calls for that shop from a browser.
- A limit on how many calls one address can start, so a page or a script cannot use up the call slot or our model
  quota.
- A guide a site's developer can follow alone, and a test page on another address that follows it.

## Non-goals (stage 5 or later)

- Several calls at once. There is still one call slot for all shops; a second caller hears "busy". This is a known
  limit, written into the guide.
- Shopify or WooCommerce connectors, payments, a privacy notice, transcript retention rules, or a licence. The licence
  must be settled before code is given to anyone (stage 5).
- Deploying. The server and proxy changes are Saif's call.

## Anti-goals

- A key or secret in the site's page. The shop id is public, and the allowed-sites list is what protects it.
- Opening anything to every site: the admin panel, phone calls and the internal routes stay same-site only.
- Taking the allowed-sites list as real security against scripts. `Origin` can be forged outside a browser; the list
  stops other *websites* from using a shop, and the per-address limit is what holds back scripts.

## Approaches considered

| | How | Trade-off |
|---|---|---|
| **A. CORS on the join call, a list per shop (recommended, my call)** | The browser's `Origin` is checked against the shop's list; `OPTIONS` preflight answered only for listed sites; the widget and the LiveKit client module served with `Access-Control-Allow-Origin: *` (public files, no cookies) | Small: the widget already calls our server by full address. Relies on browsers sending `Origin`, which they always do for this request |
| B. A per-site key in the page | The site puts a key in `TalkToOrder.start` | Anyone can read it from the page, so it protects nothing the list does not; one more thing to hand out and rotate |
| C. An iframe on our address | The site embeds our page in a frame; the frame talks to the site with `postMessage` | No CORS needed, but the microphone needs `allow="microphone"` on the frame, the cart hand-off becomes a message protocol, and the widget we already have is thrown away |

## What gets built (my calls, for Saif to check)

1. **The list, `allowed_sites`, per shop.** Website addresses, each the exact scheme, host and port
   (`https://shop.example.com`), HTTPS only, with `http://localhost` allowed for testing. Kept in the shop's folder
   next to its menu. **Only the admin edits it**, as widget.md says ("Tell us their website addresses"): a site on the
   list spends our call minutes. Owners see it but cannot change it. An empty list (the default) means the shop works
   only on our own pages.
2. **Starting a call from a listed site.** `POST /api/livekit/join` from another address is allowed only when the job
   is talk-to-order, the shop exists, and `Origin` is on that shop's list. Any other cross-site start stays 403 as
   today. The `OPTIONS` preflight is answered (204, the allowed origin echoed, `Vary: Origin`, no credentials) only
   for listed sites. The shop is in the body, which the preflight cannot see, so the preflight allows any site on
   any shop's list, and the POST makes the real check.
3. **The files the widget loads.** `/shop-files/widget.js` and `/livekit/vendor/livekit-client.esm.mjs` get
   `Access-Control-Allow-Origin: *`. They are public, the same for everyone, and sent without cookies. The widget
   already imports the client module across addresses, which needs this header.
4. **Limits on starting calls.** Per address (the same client address rule as the admin sign-in: the last
   `X-Forwarded-For` hop only from the proxy on the same machine): at most 5 call starts per 10 minutes, in memory,
   on every join (ours and other sites'). Over the limit: 429 with a plain message the widget shows. The one call slot
   and the existing call length limit stay as they are.
5. **The guide**, `docs/widget.md` (for a site's developers, not us): what to ask us for (the shop id, and your
   address on the list), the two script tags, `onOrder` and `cartItems`, HTTPS and the security headers, what
   "busy" and "too many calls" mean, and how to test on `http://localhost`.
6. **The test page on another address**, `examples/other-site/index.html`: a plain page written only from the guide,
   with its own tiny cart. An automated check serves it on a second port and drives it in jsdom against the real web
   app: a listed address gets a pass and the order reaches its cart, and an unlisted one is refused.

## Left to the builder

The exact file name for the list in the shop folder, the wording of the messages, where the rate limiter lives
(beside `_CallStart`), and the test names.

## The two open questions, settled as my calls (2027-01-02)

- **Only the admin edits the list; owners see it.** A site on the list spends our call minutes and model quota, so
  adding one is ours to decide (widget.md: "Tell us their website addresses").
- **5 call starts per 10 minutes per address** to begin with, set by `ORDER_AGENT_CALL_STARTS_PER_10_MIN`, so it can
  change without code.

## Decided while planning (my calls)

- The list is its own file in the shop's folder, `sites.yaml` (`allowed_sites: [...]`), so the admin can change it
  without touching the menu, and a broken one is treated like any broken file in a shop.
- The limit counts calls that start (a 200), checked before each start; a refused or "busy" request costs little.
