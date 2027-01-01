# Verticals

A vertical is one kind of business the voice agent can work for. Each business is a folder here: a small `vertical.yaml` that names the **job** that runs its calls, the **capabilities** (building blocks) it uses and its files, a catalogue of what it offers, and its policies.

| Part | Answers | Pizza ([pizza/](pizza/)) | Clinic ([clinic/](clinic/)) |
|---|---|---|---|
| **Job** | What is a call for? | `talk_to_order` (the default) | `front_desk` |
| **Spec** | What does the agent do, and when is it finished? | [spec 015](../specs/015-talk-to-order/spec.md) | [spec 023](../specs/023-clinic-receptionist/spec.md) |
| **Catalogue** | What does it know? | [menu.yaml](pizza/menu.yaml) | [practice.yaml](clinic/practice.yaml): providers, services, fees, hours, address |
| **Policies** | What must it always or never do? | [policies.yaml](pizza/policies.yaml) | [policies.yaml](clinic/policies.yaml) |

**Status:** the pizza shop is used by talk to order (spec 015, read by `order_agent/model/vertical.py`); the clinic by the front desk (spec 023, read by `order_agent/model/practice.py`; set-up in [docs/clinic.md](../docs/clinic.md)). Both shops are made up.

A vertical does not contain its own voice agent. It combines shared **capabilities**, built once in `order_agent/jobs/capabilities/` with no business's words in them (a test checks it):

| Capability | Job | Does |
|---|---|---|
| `catalog`, `ordering` | talk to order | find items and prices; change, read back, confirm and send an order |
| `practice_info` | front desk | a provider's days, hours and fee; services; the address and phone |
| `appointments` | front desk | free times from the calendar; book, find, move, cancel and confirm, each read back and agreed first |
| `staff_handover` | front desk | pass a question to the staff's WhatsApp |
| `care_safety` | front desk | the emergency line first; no medicine doses |

## Two kinds of policy

- **`enforced`**: must never be broken, so Python checks it. The agent cannot talk its way past it. The agent refuses to start if a folder lists an enforced policy that no capability checks.
- **`guidance`**: how the agent should speak or react. It goes into the agent's instructions, and the agent can get it wrong.

Anything about prices, money, consent or safety belongs in `enforced` wherever code can check it.

## Another business of a kind that exists

Copy the folder, then change the id, the catalogue and the policies. This needs no new code: the dentist in [tests/fixtures/verticals/dentist/](../tests/fixtures/verticals/dentist/) is the clinic's building blocks with its own files, and a test proves it runs.

A practice calls the people on its `providers` list what its `provider_word` says (`doctor`, `dentist`, `stylist`), so a salon is the same folder shape.

## Another kind of business

This needs a new spec, catalogue, policies, **and** code for any capability that does not exist yet. For example, a school (finished when an enquiry is sent; catalogue: classes, fees, dates; key policies: no admission promises, as little data about children as possible) or a hotel (`reservations`).

Privacy rules for clinics and schools must be agreed before either is used with real people.
