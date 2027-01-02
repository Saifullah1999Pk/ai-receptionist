# Data model: A clinic in the admin panel

## The business folder (in the shops folder)

| File | Holds | Written by |
|---|---|---|
| `vertical.yaml` | `id`, `kind: clinic`, `job: front_desk`, `capabilities: [practice_info, appointments, staff_handover, care_safety]`, `details: practice.yaml`, `policies: policies.yaml` | create only |
| `practice.yaml` | the `Practice` (below) | create, save, restore |
| `policies.yaml` | the standard front-desk policies; `limits` (`max_call_minutes`, `answer_seconds`) | create; save when the admin changes the limits |
| `access.yaml` | the owners' sign-ins (spec 021) | the owners endpoints |
| `history/practice-<UTC stamp>.yaml` | the practice before each save; the last 10 | save, restore |

## Practice (model/practice.py; new field marked)

- `id` (the folder's id), `name` (1-80), `sample` (always false from the panel), `address`, `phone`, `timezone`,
  `currency` (3 capitals), `provider_word` (default `provider`), `hours` (weekday -> one range "HH:MM-HH:MM").
- **`staff_whatsapp`** (new, optional): a Pakistani mobile number; kept as `+923XXXXXXXXX`.
- `emergency`: `number`, `words` (at least one). Admin only.
- `providers` (at least one): `id` (kept once given), `name`, `also` (other names), `role`, `fee` (> 0), `hours`
  (weekday -> ranges, no overlaps).
- `services` (at least one): `id` (kept once given), `name`, `minutes` (5-240), `providers` (ids that exist), `fee`
  (> 0, or none: the provider's).
- `booking`: `notice_minutes` (0 to a week), `days_ahead` (1-90).

## DeskView (what the panel reads)

`id, editable, job: "front_desk", currency, timezone, version (SHA-256 of practice.yaml), details {name, address,
phone, staff_whatsapp, provider_word, hours}, providers, services, booking, emergency, limits`, and from the web head
`calendar: "google" | "file"`.

## DeskEdit (what the panel sends)

`{details?, providers?, services?, booking?, emergency?, currency?, timezone?, limits?}`: a part left out keeps its
current value; `emergency`, `currency`, `timezone`, `limits` changed by an owner: refused.
