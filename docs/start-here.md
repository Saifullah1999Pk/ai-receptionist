# Start here

A short tour for a reviewer: what is in this repository, which parts are current, and the order to read the code in.
The [README](../README.md) has every detail; this page tells you where to look first.

## What it is

An AI receptionist that talks to people by voice. The LLM does the talking; plain Python code decides what is allowed
(what can be ordered, at what price, when an order may be sent). Three jobs are built:

| Job | Who talks to the agent | What it does | Code |
|---|---|---|---|
| Restaurant order | Restaurant staff (the agent calls them for a customer) | Places a food order within a budget and rules | `order_agent/jobs/restaurant_order/` |
| Help line | A customer calling a restaurant | Answers menu and price questions from the menu file | `order_agent/jobs/help_line/` |
| Talk to order | A customer on a shop's website | Takes a spoken order and fills the page's cart | `order_agent/jobs/talk_to_order/` |

## The three pages, and which is current

There are two voice frameworks in the repo, because the project started on one and moved to the other.

| Page | Address (local) | Framework | Jobs | Status |
|---|---|---|---|---|
| Call page | `http://localhost:7860/` | Pipecat (`order_agent/heads/voice/`) | Restaurant order | The original. Still works and is tested; the eval suite runs on it by default |
| LiveKit page | `http://localhost:7860/livekit` | LiveKit (`order_agent/heads/livekit/`) | Restaurant order, help line, phone calls | **Current**: new work goes here |
| Shop page with the widget | `http://localhost:7860/shop/demo_pizza` | LiveKit | Talk to order | **Current** (spec 015, the Monday demo) |

All three are served by one web app (`bot.py`). The LiveKit agent runs as a second process. Whether to keep both
frameworks is an open question (README, Roadmap item 2): retiring Pipecat would remove the original call page.

## How the code is layered

Each layer only uses the ones below it; `tests/test_architecture.py` fails if that breaks.

```
heads/        the ways in: Pipecat voice, LiveKit voice and phone, a local HTTP API. Pages live with their head.
jobs/         what a call is for: its instructions, tools, checks and report. capabilities/ holds parts jobs share.
controller/   runs one call: transcript, timers, tool calls, the ending, the report. No voice framework.
model/        rules and data: menus, briefs, the rules engine, a shop's package (vertical.py). No voice, no LLM.
```

A shop is data, not code: `verticals/pizza/` holds the demo shop's menu, fees, hours and policies, checked when the
server starts. The shared ordering parts in `jobs/capabilities/` contain no shop's words; a test checks that too.

## Reading the talk-to-order work (spec 015) in order

1. [`specs/015-talk-to-order/spec.md`](../specs/015-talk-to-order/spec.md): what it must do, the order's states, the
   decisions. [`widget.md`](../specs/015-talk-to-order/widget.md) is how a site adds it, and the roadmap.
2. `verticals/pizza/`: `menu.yaml`, `policies.yaml`, `vertical.yaml`: the shop as data.
3. `order_agent/model/vertical.py`: loads and checks a shop's files.
4. `order_agent/jobs/capabilities/`: `catalog.py` (`find_item`) and `ordering.py` (`set_item`, `read_back`,
   `submit_order`, the yes rules). **The heart of it**: this is where an order is checked and when it may be sent.
5. `order_agent/jobs/talk_to_order/`: `job.py` puts the capabilities together, `guard.py` drops sentences with invented
   prices or an early "it's in your cart", `report.py` is the call's record.
6. `order_agent/heads/livekit/cart.py`: asks the page (by LiveKit RPC) to add the order, and what the cart holds.
7. `order_agent/heads/livekit/page/shop/`: `widget.js` (the part a site would add) and `shop.js` (the demo shop's own
   cart, standing in for a real site).
8. Tests: `tests/test_ordering_capability.py` reads as a list of the behaviours, many named after the call that found
   them. [`research.md`](../specs/015-talk-to-order/research.md) has the checks, both reviews and every decision.

## Running it

```bash
uv sync
PYTHONIOENCODING=utf-8 uv run python bot.py          # the web app (all three pages)
uv run python -m order_agent.heads.livekit dev       # the LiveKit agent
uv run pytest                                        # the unit tests: no network
```

`.env` needs a Gemini key, and for LiveKit its URL, key and secret (README, Quick start).

## Things that look odd

- **The name.** The repository is `ai-receptionist` (renamed 2026-12-27); the code still says `order_agent` /
  `order-agent`, kept until a planned rename so the server and the widget do not break.
- **Scripts in the root** (`run_suite.py`, `replay_calls.py`, `turn_test.py`, ...) are developer tools; the README's
  Project layout says what each does. `bot.py` is the only one a deployment runs.
- **`spike/`** is the first go/no-go experiment, kept as evidence.
- **`heads/voice/call_request.py` and `call_slot.py`** only point to their new home in `heads/shared/`.
- **`specs/`** has one folder per feature (spec, plan, tasks); the code's comments refer to their FR numbers.

## Not built yet

- **Putting the widget on another website**: the server accepts calls only from its own pages, and the demo is behind
  a login. Needs an allowed-sites list and limits on starting calls (widget roadmap, stage 4).
- **An admin panel per restaurant** to edit menus: menus are files today (widget roadmap, stage 6).
