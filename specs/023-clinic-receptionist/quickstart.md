# Quickstart: checking spec 023

## Offline (no keys, no network)

```bash
uv run pytest tests/test_practice.py tests/test_slots.py tests/test_phone_numbers.py tests/test_appointments.py \
    tests/test_care_safety.py tests/test_front_desk.py tests/test_clinic_head.py
uv run pytest            # everything, including the pizza shop's tests (SC-006)
```

Expected: all pass. `test_front_desk.py` includes the dentist fixture built with no code (SC-003) and the
never-claim-before-the-answer checks (SC-005); `test_slots.py` the random calendars (SC-002).

## Text mode (free LLM, no calendar keys)

Start the LiveKit head locally as `ORDER_AGENT_LIVEKIT_NAME=order-agent-test`, open the call page, choose the
front desk and the demo clinic, and type as the patient: ask for Dr Khan's hours and fee; book a time; say "my
father has chest pain". Expected: the folder's answers, a booking in the memory calendar (in the report), the
emergency line first, and "WhatsApp is not set up" said truthfully.

## Live (SC-001; needs Saif's accounts, see docs/clinic.md)

1. Google: a service account, its JSON key outside the repo, and a test calendar shared with its email ("Make
   changes to events"); set `ORDER_AGENT_GOOGLE_KEY_FILE` and `ORDER_AGENT_CALENDARS=demo_clinic=<calendar id>`.
2. Meta: a developer app with WhatsApp, the test number, Saif's number added as a recipient; set the token, the phone
   number id and `ORDER_AGENT_STAFF_WHATSAPP`. From the phone, send "hi" to the test number (opens 24 hours).
3. Call the clinic from the page and book. Expected: the event in Google Calendar at that time with the doctor and
   name, and the WhatsApp message on the phone. Then move it and cancel it: the event moves, then is marked cancelled,
   with a message each time.
