# The admin panel's API

Every answer is JSON, `Cache-Control: no-store`. Every POST or DELETE: `application/json`, from our own address, or
403/415. Without a session: 401. An owner asking for another shop: 404.

| Method and path | Who | Does |
| --- | --- | --- |
| GET `/admin`, GET `/admin-files/{name}` | anyone | the page and its files (only the listed names) |
| POST `/api/admin/login` `{user, password}` | anyone | sets the session cookie; 401 with one plain message for any wrong sign-in; 429 when paused |
| POST `/api/admin/logout` | signed in | clears it |
| GET `/api/admin/me` | signed in | `{user, role, shop}` |
| GET `/api/admin/shops` | signed in | the shops they may see: `{id, name, editable, error}` |
| POST `/api/admin/shops` `{id, name, currency, timezone}` | admin | makes a shop |
| GET `/api/admin/shops/{id}` | admin, its owner | `{details, sections, toppings, currency, timezone, limits, version, editable}` |
| POST `/api/admin/shops/{id}` `{edit, version}` | admin, its owner | saves; 409 when stale; 422 with the reason when a check fails |
| GET `/api/admin/shops/{id}/history` | admin, its owner | `[{name, saved_at}]` |
| POST `/api/admin/shops/{id}/restore` `{name, version}` | admin, its owner | brings a version back (as a save) |
| GET `/api/admin/shops/{id}/owners` | admin | `[user]` |
| POST `/api/admin/shops/{id}/owners` `{user}` | admin | adds an owner; answers the one-time password once |
| DELETE `/api/admin/shops/{id}/owners/{user}` | admin | removes one |
| POST `/api/admin/password` `{current, new}` | owner | changes their own password (at least 12 characters) |

When the admin settings are missing, every `/api/admin/*` answers 503 `{error: "not_set_up"}` and the page says so.
