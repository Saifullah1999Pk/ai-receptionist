# The front desk: a clinic's phone line (spec 023)

A caller rings a business and the agent answers as its automated assistant. It answers questions about the business's
providers, services, fees, hours and address; books, moves, cancels and confirms appointments in the business's
Google Calendar; sends the caller a WhatsApp message after each change; and, for a practice, never gives medical
advice: it tells an emergency to call 1122 and passes other clinical questions to the staff on WhatsApp.

The demo business is a made-up clinic, [verticals/clinic/](../verticals/clinic/). Other businesses are made and kept in
the admin panel ([docs/admin-panel.md](admin-panel.md), spec 025), with no code change. A second business of the same
kind is only a folder: the dentist in [tests/fixtures/verticals/dentist/](../tests/fixtures/verticals/dentist/) runs on the
same code. See [verticals/README.md](../verticals/README.md) for the folder and its building blocks, and
[spec 023](../specs/023-clinic-receptionist/spec.md) for what it must do.

## Without any accounts

Nothing below is needed to try it. Without the settings, each business's calendar is kept in a file on the server,
`reports/front-desk/<business id>.json` (ignored by git; it holds the made-up callers' names and numbers), and every
WhatsApp message is reported as not sent, truthfully: the agent says so. The start-up log says which is in use:

```
Front desk: calendars kept in reports/front-desk/ (ORDER_AGENT_CALENDARS not set); WhatsApp not set up: messages are reported as not sent
```

The scripted text mode below keeps its calendar in memory for that one run.

Start the LiveKit head as a test agent (never as `order-agent`, the server's), open the call page, and choose "Call a
business's front desk" and Shifa Family Clinic. Or, with no browser, a scripted call in text mode:

```bash
uv run python livekit_textsim.py --job front_desk --choice demo_clinic --out /tmp/desk \
    --caller-lines "When is Dr Khan in?|I'd like a consultation with her on Monday morning.|The first one.|Ali Raza, 0300 1234567.|Yes, please book it.|Thank you, bye."
```

## A real Google Calendar (free)

1. In the [Google Cloud console](https://console.cloud.google.com/), make a project and turn on the **Google
   Calendar API** for it.
2. Under **IAM and admin > Service accounts**, make a service account, then **Keys > Add key > JSON**. Keep the
   downloaded file **outside the repository** (for example in your user folder); it is a password.
3. In [Google Calendar](https://calendar.google.com/), make a new calendar for the demo. In its **Settings and
   sharing**, share it with the service account's email address with **Make changes to events**, and copy its
   **Calendar ID** (under "Integrate calendar").
4. In `.env`:

   ```
   ORDER_AGENT_GOOGLE_KEY_FILE=C:/Users/you/keys/clinic-calendar.json
   ORDER_AGENT_CALENDARS=demo_clinic=<the calendar id>
   ```

The agent's bookings appear as events named "provider: service: caller". Anything else you put in that calendar (a
lunch break, a holiday, "Dr Khan on leave") is busy time for every provider, even if Google shows it as "Free" (all-day
events are, by default). Delete an event to free its time.

## WhatsApp (Meta's free test number)

1. At [Meta for Developers](https://developers.facebook.com/), make an app with the **WhatsApp** use case. It comes
   with a test business number.
2. On the app's **WhatsApp > API Setup** page, note the **Phone number ID** and copy an access token (the temporary
   one lasts 24 hours; a system user's token in Business settings lasts longer).
3. Still on that page, add the phones that may receive messages as recipients (up to five) and verify each with its
   code.
4. In `.env`:

   ```
   ORDER_AGENT_WHATSAPP_TOKEN=<the token>
   ORDER_AGENT_WHATSAPP_PHONE_ID=<the phone number id>
   ORDER_AGENT_STAFF_WHATSAPP=03XX XXXXXXX
   ```

   The staff number is where the sample clinic's questions are passed; leave it out and the agent gives the clinic's
   number instead. A business made in the admin panel uses its own staff number, set there, and never this one.
5. **From each of those phones, send the test number a message ("hi") first.** The agent sends plain text messages,
   which WhatsApp delivers only within 24 hours of the person's last message to the business. Otherwise Meta refuses
   it, and the agent tells the caller the message could not be sent.

## The live check (SC-001)

With both set up, call the clinic from the page and book a time. Expected: the event in the Google Calendar at that
time, with the provider and the caller's name, and the WhatsApp message on the phone. Then call again, give the same
number and the day, and move it, then cancel it: the event moves, then is cancelled, with a message each time.

## What it does not do yet

- A real phone number, or calls over WhatsApp: calls start from the web page.
- SMS, and reminders the day before that the patient answers (those need WhatsApp to reach our server).
- Choosing a business's Google Calendar in the admin panel: it is set on the server (`ORDER_AGENT_CALENDARS`).
- Real patients: the privacy rules (what is kept, for how long, who may see it) must be agreed first.
