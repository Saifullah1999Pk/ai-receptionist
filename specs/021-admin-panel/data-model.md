# Data model: the shops folder

```
<ORDER_AGENT_SHOPS_DIR>/            (default shops/, git-ignored)
  <Shop.id>/
    vertical.yaml                  id, kind: restaurant, capabilities [catalog, ordering], catalogue: menu.yaml,
                                   policies: policies.yaml  (written once, when the shop is made)
    menu.yaml                      the catalogue, in the format of verticals/pizza/menu.yaml, sample: false
    policies.yaml                  a copy of standard/policies.yaml
    access.yaml                    owners: [Owner]  (never served)
    history/menu-<UTC time>.yaml   the last 10 menus before a save
```

## Shop

| Field | Constraint |
| --- | --- |
| `Shop.id` | lowercase letters, digits and `_` (today's rule); unique across the samples and the shops folder; set once |
| `Shop.name` | 1 to 80 characters |
| `Shop.currency` | 3 capital letters (as the menu has it today); admin only |
| `Shop.timezone` | an IANA time zone name the server knows; admin only |
| `Shop.version` | SHA-256 of `menu.yaml` |

## Item and Topping (the menu's own models, `order_agent/model/vertical.py`)

| Field | Constraint |
| --- | --- |
| `Item.id`, `Topping.id` | lowercase letters and digits joined by `-` (today's rule); unique in the shop; made from the name when new, kept on later edits |
| `Item.price`, `Item.sizes`, `Topping.price` | more than 0; an item has one price or prices by size, not both |

## Owner

| Field | Constraint |
| --- | --- |
| `Owner.user` | 3 to 40 characters of letters, digits, `.`, `_`, `-`; unique across every shop and the admin |
| `Owner.hash` | `scrypt$n$r$p$salt$key`; never leaves the server |
| `Owner.password` | at least 12 characters (set by the owner or the one-time password, 16 random characters) |

## Identity (the signed session)

| Field | Constraint |
| --- | --- |
| `Identity.role` | `admin` or `owner` |
| `Identity.shop` | the one shop an owner may see; none for the admin |
| `Identity.stamp` | 16 characters of an HMAC-SHA256, under the session secret, of the stored hash (the admin's: of the admin password); a token can be read by its holder, so the stamp tells nothing about a password (the review); a changed password ends the session |
| `Identity.expires` | 12 hours after sign-in |

## Lockout

| Field | Constraint |
| --- | --- |
| `Lockout.misses` | 5 wrong passwords for one user name from one client (behind our proxy, the last `X-Forwarded-For` address) |
| `Lockout.pause` | 15 minutes |

## Edit (what the page sends)

`details` (`Shop.name`, fees, tax, minimum order, delivery minutes and areas, opening hours, payment), `sections`
(name, items), `toppings`; the admin only: `Shop.currency`, `Shop.timezone`, the policy limits.
