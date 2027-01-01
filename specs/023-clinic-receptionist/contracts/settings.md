# Contract: settings (spec 023)

In the server's `.env`, never in the repo. All optional: without them the clinic still runs, on a calendar kept in a
file (`<reports dir>/front-desk/<business id>.json`: LiveKit runs each call in its own process on Linux, so one kept in
memory would start empty every call) and with messages reported as not sent (the log says so at start).

| Setting | Holds |
|---|---|
| `ORDER_AGENT_GOOGLE_KEY_FILE` | Path to the Google service account's JSON key, outside the repo |
| `ORDER_AGENT_CALENDARS` | `business_id=calendar_id` pairs, comma-separated (`demo_clinic=abc@group.calendar.google.com`) |
| `ORDER_AGENT_WHATSAPP_TOKEN` | The WhatsApp Cloud API access token |
| `ORDER_AGENT_WHATSAPP_PHONE_ID` | The test business number's phone number id |
| `ORDER_AGENT_STAFF_WHATSAPP` | The staff's WhatsApp number, E.164 (`+923...`) |

The head passes what is set (`calendar`, `messenger`, `staff_number` in the call's settings view); the job registry
fills in the rest. A business with no calendar in `ORDER_AGENT_CALENDARS` uses the file calendar. Without a token and phone id, the
patient's and staff's messages use `NoMessenger`; without a staff number, `pass_to_staff` answers `failed` and the
agent gives the clinic's phone number.
