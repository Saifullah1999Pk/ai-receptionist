# Adding "Talk to order" to your shop's website

This guide is for the developers of a shop's website. With two script tags, your site gets a "Talk to order" button:
your customer says what they would like, our voice assistant checks it against your menu and reads it back, and
after a clear yes it hands the order to your site's own cart. Your customer checks out on your site as usual; the
assistant takes no payment and asks for no personal details.

## What to ask us for

1. **Your shop's id**, for example `corner_cafe`. Your menu, prices and opening hours are kept in our admin panel.
2. **Your website's address on your shop's list.** Give us every address the widget will run on, exactly as the
   browser shows it, without a path: `https://www.corner-cafe.pk`, and `https://corner-cafe.pk` if both are used.
   Only `https://` addresses are allowed, and `http://localhost` for testing on your own machine. A name in other
   letters (`https://bäckerei.de`) is fine: we store it as the browser sends it (for a name with ß or ς, give us
   its `xn--` form). A site that is not on
   the list cannot start calls for your shop.
3. **Our server's address**, written below as `https://OUR-SERVER`.

## The two script tags

On every page that should have the button, with your shop's id:

```html
<script src="https://OUR-SERVER/shop-files/widget.js"></script>
<script>
  TalkToOrder.start({
    shop: "corner_cafe",
    onOrder: async (order) => {
      // put order.items in your cart; answer what happened
      return { status: "added" };
    },
    cartItems: async () => [],  // optional: what the cart already holds
  });
</script>
```

The button appears at the bottom right of the page. The widget loads the voice-call library from our server too, and
needs nothing else: no key, no build step and no cookies.

## `onOrder(order)`

Called once the customer has agreed to the order read back to them. `order` looks like this:

```json
{
  "order_id": "5b1f0c6e9a0d4c7e8f2a1b3c4d5e6f70",
  "items": [
    {"id": "chicken-tikka", "size": "medium", "quantity": 3, "toppings": []},
    {"id": "cola-500ml", "size": null, "quantity": 1, "toppings": []}
  ]
}
```

- `id` is the item's id in your menu in our admin panel; make your cart's item ids the same. `size` is `null` for an
  item without sizes, and `toppings` holds topping ids.
- Look prices up in your own system. The order carries none on purpose.
- **Answer** `{status: "added"}` once the items are in the cart, or `{status: "failed", reason: "..."}` with a short
  reason the assistant can say ("that pizza is sold out"). Anything else, an error thrown, or no answer in time (10
  seconds, unless we set your shop differently) is a failure, and the assistant tells the customer it could not
  confirm.
- **The same `order_id` twice is the same order.** If `onOrder` is called again with an id you have seen, add nothing
  and answer as before.

## `cartItems()` (optional)

Before reading the order back, the assistant asks what the cart already holds, so it can say "you already have one
cola in your cart". Return the items in the same format as `order.items`, or leave `cartItems` out.

## Good to know

- **HTTPS.** Browsers allow the microphone only on `https://` pages (and on `http://localhost`). Without it the widget
  says "The microphone needs a secure (https) page."
- **Security headers.** If your site sends a `Content-Security-Policy`, allow `https://OUR-SERVER` in `script-src` and
  `connect-src`, and our voice service (`wss://*.livekit.cloud` and `https://*.livekit.cloud`) in `connect-src`. The
  widget adds its own `<style>` element, so `style-src` needs `'unsafe-inline'`, or the button appears unstyled. If
  your site sends a `Permissions-Policy`, allow `microphone=(self)`.
- **"Someone is already on a call."** For now our assistant takes one call at a time, for all shops. A second caller
  is told to try again in a few minutes.
- **"Too many calls from here just now."** One address can start only a few calls in 10 minutes (5 to begin with).
  It keeps a page or a script from using up the line.
- **The list is not a password.** A browser always says which site a page comes from, and our server refuses sites
  that are not on your list. A program outside a browser can claim to be any site, so the list keeps other *websites*
  from using your shop, and the limit on calls is what holds back programs.
- **What is kept.** Our server keeps the call's transcript and the order for the shop's records. It keeps no audio,
  unless we record calls for testing, which we tell you about first.

## Testing on your own machine

1. Ask us to add `http://localhost:8000` (or the port you use) to your shop's list.
2. Serve your page from that address, for example `python -m http.server 8000` in its folder.
3. Open `http://localhost:8000` in Chrome or Edge, press "Talk to order", allow the microphone, and order.

A complete small page to start from, with its own cart: [examples/other-site/index.html](../examples/other-site/index.html).

## A clinic's website: "Talk to reception" (spec 026)

A clinic, a dentist or another business with a front desk uses the same script. The button says "Talk to reception";
the caller talks to the business's front desk (its providers, hours, fees and appointments, as on our call page), and
there is no cart, so the page gives nothing but the business's id:

```html
<script src="https://OUR-SERVER/shop-files/widget.js"></script>
<script>
  FrontDesk.start({ business: "pearl_dental" });
</script>
```

Ask us for the same things as a shop: the business's id, your website's addresses on its list, and our server's
address. Everything under "Good to know" and "Testing on your own machine" applies as written, with "Talk to
reception" for "Talk to order". Use one start per page (`TalkToOrder.start` or `FrontDesk.start`); a second is
ignored. The assistant asks a caller for their name and WhatsApp number only to book, change a booking or pass a
question on, and never gives medical advice. A page to start from:
[examples/other-site/clinic.html](../examples/other-site/clinic.html).
