# The admin panel's API: what changes (spec 021's contract stays)

| Method and path | Who | Change |
| --- | --- | --- |
| GET `/api/admin/shops` | signed in | each entry also has `job` (`talk_to_order` or `front_desk`) |
| POST `/api/admin/shops` `{id, name, currency, timezone, job?, provider_word?}` | admin | `job: "front_desk"` makes a front desk; `provider_word` (default `doctor`) |
| GET `/api/admin/shops/{id}` | admin, its owner | a front desk answers a DeskView (data-model.md) with `calendar` |
| POST `/api/admin/shops/{id}` `{edit, version}` | admin, its owner | for a front desk, `edit` is a DeskEdit; 409 stale; 422 with the reason |
| GET `/api/admin/shops/{id}/history`, POST `.../restore` | admin, its owner | for a front desk, the practice's history |
| POST `/api/admin/shops/{id}/sites` | admin | 422 for a front desk: "The widget is not for front desks yet." |

Nothing else changes: sign-in, sessions, owners, the same-site and JSON rules, 503 when not set up.
