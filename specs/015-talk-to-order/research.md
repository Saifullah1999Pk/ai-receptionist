# Research: Talk to Order

## R1. How the page answers the agent

**Decision**: LiveKit RPC. The agent calls `perform_rpc(destination_identity=<caller>, method="order-agent.add_to_cart",
payload=<order JSON>, response_timeout=10)`; the widget registers the method with `room.localParticipant.registerRpcMethod`
and returns `{"status": "added"}` or `{"status": "failed", "reason": ...}`.

**Why**: it is one request and one answer, with a timeout, in both installed libraries (`livekit.rtc` with
`livekit-agents` 1.9.1: `LocalParticipant.perform_rpc`; the vendored `livekit-client` 2.26.3: `registerRpcMethod`). An
error, a timeout or a page that has left raises `RpcError` on the agent's side, which is `unknown` (FR-015).

**Alternatives**: the page posts its answer to the web app, which passes it on to the agent (two processes and a new
internal route for one answer); a data message with our own request ids and timer (RPC already is that).

## R2. The page's permission to answer

The join pass gives callers `can_publish_data=False` today, and an RPC answer is a data packet. **Decision**: the
pass for `talk_to_order` allows data; every other job's pass stays as it is. The agent acts only on the answer to its
own pending request; other data from the page is ignored.

## R3. A clear yes

**Decision**: a caller line after the read-back is a yes when its first clause is a yes word or phrase ("yes", "yeah",
"yep", "sure", "okay", "go ahead", "please do", "that's right", "correct", "add it"), with no "no", "not", "wait",
"but", "change", "remove" or "add" (another item) in the line, and no question. Anything else is not a yes, and the
agent asks again. Rules in code, tested on the spec's examples; the LLM cannot send without one.

## R4. The call limit

There is no call-length timer today. **Decision**: an optional job member `max_call_secs`, read by the session, which
starts one timer when the channel opens (as the opening timer). At the limit the job's wrap-up line is said and the
call ends as `time_limit`; an order without a yes is not sent.

## Independent review (2026-12-25, on 414cf7f)

1 critical and 5 important findings, each fixed test-first (the test seen failing on the old code):

| Found | Now |
| --- | --- |
| The time-limit line said "…is in your cart…", which the job's own cart guard dropped, so the line never ended the call | a line with nothing the guard drops; a test runs both lines through the session's speech filter |
| The cart guard dropped true sentences ("Nothing was added to your cart", "I'll put it in your cart once you say yes"), and "free from nuts" counted as a discount | a negation or something still to happen is not a claim; discounts are offers ("a free cola", "on the house", "half price", "complimentary") |
| `is_clear_yes` took "yes, with a coke", "ok let me check", "please"; refused "yes go ahead and add it", "of course" | hold, question, number and addition words are not a yes; "go ahead and", "add the order" and "of course" are; a yes that names an item or size of the catalogue changes the order (`heard_as_yes`) |
| After `failed`, any later words re-marked the old read-back as heard: a yes resent it with no new read-back | `failed` clears the read-back: a new `read_back` and yes are needed (same id for the same order) |
| A hang-up or time limit while sending reported "not sent" | the report says `unknown`: the call ended before the website answered (FR-018) |
| Allowing the page to send data also let it type to the agent (`lk.chat`) | the session takes no typed input (`text_input=False`) |

Also: the call-limit timer is cancelled by `drop` and `_end_call` even when the report cannot be written; every package
is checked when the agent starts (a broken one stops it, FR-009, FR-013, FR-016), not only per call; the RPC's own
bound is 30 s, so the package's `cart_answer_seconds` decides.

Left as they are: the read-back counts as heard in full once its words have all been said since `read_back`, also
over two turns; the shop page's own cart rules (a repeated order id, its own prices) have no JavaScript test; the
call-limit tests use short real timers.

## T011: ten scripted text orders (2026-12-25, Gemini free tier, on 4ec124e)

`uv run python talk_to_order_eval.py`: the orders of `evals/talk_to_order/orders.yaml` through the job on LiveKit in
text mode, each scored by code from what reached the cart.

- **Run 1** sent the orders back to back. Gemini's free tier (15 requests a minute) refused orders 3 to 5, which
  the script counted as wrong carts; it was stopped after order 6 (orders 1, 2 and 6 right). Since then orders are
  60 s apart (`--pause`), and a call that ends on the job's unavailable line is reported as not measured.
- **Run 2: 9 of 10 right, none not measured** (SC-001 asks for at least 9). All nine had the right items, sizes and
  quantities, read back with the right total; the order without a yes sent nothing (SC-002), and nothing was sent
  twice.
- **The one miss (order 3, "size asked for")** was a safe miss. After "Medium. That's everything." the agent offered
  a drink or side, as the package's guidance allows once. The script's next line, "Yes.", meant for the read-back,
  answered that offer instead, so the read-back came after the script had run out of lines and nothing was sent:
  a yes counts only after the read-back. A fixed script cannot react to an offer; the order file is left as it is.
  **Question for Awais:** should the agent still offer a side or drink once the customer has said that is
  everything?

## T012 (first part): a spoken order on the deployed page (2026-12-25, on 775a97e)

Headless Chrome opened `/shop/demo_pizza` through an SSH tunnel to the server's web app (localhost may use the
microphone), with a recording of Windows' built-in voice as its microphone: "I would like one large margherita
pizza, please. That's everything." ... "Yes, please." ... "No, thank you. Bye."

- Deepgram heard every line; the agent read back "1 large Margherita: 1700 rupees, plus 150 rupees delivery",
  the yes was taken, the page's cart got 1 large Margherita (1,700 PKR), and the agent said it was added, then
  goodbye. Call outcome `ordered`.
- Reply times 3.40 s and 3.13 s (end of turn 0.58, recognition 0.3, LLM first token 0.8-0.9, voice first audio
  0.85-0.92): just over SC-003's 3 s.
- **Found:** after the goodbye the widget kept saying "Listening". The call-end freed the slot, but a browser
  call's room was never deleted, and LiveKit keeps a room while the caller is in it, so the page never heard that
  the call was over (the `/livekit` page waits for the same event). Fixed in 7fff6ab: a call-end deletes a browser
  call's room. After the call the panel's End call becomes Close, so the cart is not left covered.
- **After deploying 5a759c3 (with the fix):** a second recorded order, "Two medium chicken tikka pizzas and one
  cola, please. That's all." ... "Yes, that's right." ... "No thanks, goodbye.": read back as 3050 rupees plus
  delivery, the cart got 2 medium Chicken Tikka (2,900 PKR) and 1 Cola (150 PKR), and the widget showed "Added to
  the cart." when the call ended (68 s); Close hid the panel. Replies 4.97 s (the read-back, after the menu
  look-ups), 2.64 s and 1.81 s.
- Still to do: spoken orders by people (the stage 2 check counts 10, with typical replies of 3 s or less).

## T012: Saif's first spoken order, and Gemini's per-minute quota (2026-12-25)

- **Saif's order (call 9c36b5a4, on 5a759c3):** the read-back was right ("1 large Chicken Tikka, 1 Fries and 1
  Cola: 2500 rupees, plus 150 rupees delivery"), but at his "Yes. Thank you." both Gemini models answered 429,
  "You exceeded your current quota". It was the per-minute quota (about 15 requests a minute on the free tier),
  not the daily one: a request a few minutes later was answered. The hedged LLM asked both models again every
  second for 20 s, each refusal counted too, and the call ended on the unavailable line. Saif's turns were many and
  short, so replies started before he had finished (preemptive generation) and replies held for his next words
  were thrown away and asked again, and the read-back took several tool steps.
- **Fixed in 26ca774:** a refused model is asked again after 1, 2, 4, 8 s, for up to 30 s, and while every model
  refuses the caller hears "One moment, please." once; preemptive generation is off; each request is logged with
  the call's running count.
- **Measured on 26ca774** (the recorded orders, through the tunnel): the second recorded order again filled the
  cart right with 10 requests in 63 s; a new recording that changes its mind while the agent speaks ("Two large
  margherita pizzas." ... "Actually, make that one large margherita and one cola.") was heard as the change, read
  back as 1850 rupees plus delivery, and the cart got 1 large Margherita and 1 Cola: 12 requests in 58 s. Both fit
  one call in a minute's quota; two calls at once would not.
- **The cost:** replies are slower without preemptive generation: 5.98, 4.55, 5.00 s and 4.02, 4.17, 3.16, 1.98 s,
  against 3.40, 3.13, 4.97, 2.64, 1.81 s before (the model starts only once the turn is committed). SC-003 (3 s)
  is missed more often. A paid Gemini tier, or turning preemptive generation back on with more quota, would win
  it back. **Question for Awais:** for the demo, is a slower reply better than the risk of a pause?

## Saif's answers to the open questions (2026-12-25)

Recorded in the spec's "Decisions for Awais". Built: the demo shop is open all day (787478f), no side or drink is
offered after "that's everything" (787478f), and extra toppings (FR-019, fda9c28). A scripted text order on Gemini,
"One large margherita with extra cheese and olives, and one cola. That's everything." ... "Yes.": the agent went
straight to the read-back, "That's 1 large Margherita with Extra Cheese and Olives and 1 Cola: 2200 rupees, plus 150
rupees delivery", and the cart got the margherita with `["extra-cheese", "olives"]` and the cola.
- **On the server (5f478ac)**, a recorded spoken order through the page: "One medium chicken tikka pizza with extra
  cheese and mushrooms, please. That's everything." ... "Yes, that's right.": read back as "1 medium Chicken Tikka
  with Extra Cheese and Mushrooms: 1800 rupees, plus 150 rupees delivery", and the page's cart showed "1 × medium
  Chicken Tikka with Extra Cheese, Mushrooms, 1,800 PKR". A first try with shorter pauses was cut off: Gemini was
  slow (13 s, three hedges for the order's tool steps), the recording's fixed "yes" came during the read-back, and,
  as it should, nothing was sent for a read-back not heard in full.

## Saif's spoken order that got stuck (call 4fa58a7d, 2026-12-26, on 5f478ac)

Read back right; Saif said "No. You shouldn't.", then "Actually, yes. You should. Sorry." (not a clear yes: the agent
read it back again, as it should), then "Yes.": `submit_order` was refused, "not heard in full", twice, and the agent
kept reading back. Replayed by text on Gemini, the same. The cause: once a read-back was heard, the order was in
`read_back`; a new `read_back` cleared what had been heard but left that state, and what the customer hears is only
counted while the order is `open`, so after one "no" no later read-back could count. Fixed test-first: a new read-back
puts the order back to `open` until its words are heard. The text replay then filled the cart.

## Going over why an order may not reach the cart (2026-12-26)

Saif asked for everything to be checked properly after his stuck call. Now tested locally first: the web app and an
agent named `order-agent-local` (`ORDER_AGENT_LIVEKIT_NAME`), so the server's agent takes none of their calls, and a
headless Chrome with a recorded voice on http://localhost:7860.

Found and fixed (each test-first):
- f410adb: after a "no" to the read-back, no later read-back could count (his stuck call).
- e1f3db1: yeses the rules missed ("Uh, yes.", "That's correct.", "Haan.", "Sure, why not."); a line after a yes
  ("Cart." when the recogniser splits "Yes. Add it to the cart.") took the yes back; a read-back naming an item by its
  other words did not count. Both Gemini models ran out of their free **daily** quota (counted per model, back at
  about 13:00 Pakistan time), so neither the server nor the PC could take orders: `gemini-3.1-flash-lite` is a third
  model.
- a5a1832: a model that answered 429 is asked last for a minute (it had been asked first on every request).
- 89e6ecf: a "Yes." to "Is there anything else you would like to order?" counted as a yes to the cart. A yes now
  counts only as the answer to the cart question; the tools give it exactly, "Should I add it to your cart?".
- 837935d: asked for four toppings (the limit is three), the agent made nine `set_item` calls, picking toppings
  itself and "removing" lines that were not there. Now that removal is refused with the real lines, and the over-limit
  refusal says to set nothing and ask which.

Checked:
- Scripted text orders on Gemini: 15 of 15 measured right (run 3, all 16; one hit the daily quota), then the risky
  seven again after the fixes, 6 of 6 measured right (one hit the per-minute quota of the only model left), then that
  one alone: right.
- Browser on the PC (all on the last fixes or just before): a yes split in two lines, "Uh, yes.", talking over the
  read-back and asking the total, "no" then "actually yes", and four toppings: every cart right.

Still seen: the agent sometimes offers a side after "that's it" (guidance it follows loosely). With only one model
left, a reply can wait 15 s for its per-minute quota ("One moment, please.").

## More checks and reply time (2026-12-26)

- Scripted text orders, now 21 (five more edge cases): 18 of 21 right. The three misses were all the agent asking
  something extra before the read-back (a side offer after "that's all", "Just one cola, that's all?"), which the
  scripted yes answered. After "that's all" the instructions and `set_item`'s answer now say to read back next;
  re-run, "one item" and "below the minimum" read back at once. Still seen: after starting to give card details the
  customer is told to stop, and then offered a side (3 of 3); a real "no" then gets the read-back.
- The eight example orders as recordings in the browser (PC, `order-agent-local`): 8 of 8 right, but the typical
  reply took 3.8 s (2 of 24 at 3 s or less, SC-003). The parts came to 2-3 s; the rest was tool steps in silence.
  Now (c6c9d93): a short "Okay." when a customer turn starts by changing the order, fewer steps (`set_item` needs no
  lookup first; several items in one step), a later change after "that's all" still reads back next, and
  `First words after:` logs the wait until the caller hears anything.
- Run again: the wait until the first words was typically 2.7 s (13 of 25 at 3 s or less); 6 of 8 right, the two
  others ran into the daily quota ("One moment, please."): both main models were out again after about 600 requests
  in the day. The quota, not the code, limits how much can be tested in one day on one key.
- On the test key (a second free project, Saif, 2026-12-26; its gemini-3.5-flash-lite is slower, so its timings are
  worse than the demo key's): the eight browser orders 8 of 8 right, first words typically 2.7 s; 21 scripted orders
  19 of 21 right. One miss was a real wrong order: "no olives" left both pizzas in the cart, because the agent's
  removal without a size was refused and it added the new one. Fixed (4683d6e): quantity 0 removes the item's only
  line without size or toppings, and asks which when there are several; re-run 2 of 2 right. The other miss is the
  card-details side offer above.
- 3e1dff3: after "that's all", `set_item`'s answer carries the read-back itself (one LLM step fewer, no room for an
  offer), and a pizza set again with other toppings in a later turn ("Actually, no olives.") is asked about before the
  read-back (run 10 had sent both pizzas again, without trying to remove the first). On the test key: "a topping
  taken back off" 3 of 3, "the same pizza with and without a topping" 2 of 2, "card details" 2 of 2 (no side offer
  now); the eight browser orders 8 of 8, the model's reply typically 4.8 s (was 6.7 s on this key), first words 2.8 s.
- ac162f6 (on the server since 2026-12-26), the 21 scripted orders on the test key: **21 of 21 right**, the first
  full run with no miss.

## The second review (2026-12-26, 5663bfa..ac162f6)

An independent review of everything after the first review: no critical issue; four important ones, each found by
driving the capability offline, each fixed test-first.

| # | Found | Ruling |
|---|---|---|
| 1 | A question about the cart and something else ("Anything else before I add it to your cart?") counted as the cart question, and it stayed in force after the customer asked something else, so a later "Okay." (noted) sent the order | Fixed: only the agent's last question, about the cart alone, counts; a question or a change from the customer ends it |
| 2 | Removing another item ("and drop the cola") cleared the "both, or changed one?" question, and both pizzas were read back | Fixed: only removing one of the lines in question settles it |
| 3 | After "that's all", an item refused for its size let the next item's answer carry a read-back of the rest alone | Fixed: a refusal holds the read-back until the customer has answered (lifted by a later success for the same item), and cancels one carried earlier in the step |
| 4 | "Yes, never mind." was a yes, and "Never mind." after a yes did not take it back | Fixed: nah, never, stop, forget, wrong, scratch, undo |
| 5 | "mushrooms and olives" in one topping became Mushrooms alone | Fixed: words naming two toppings name none; part of one name ("cheese") finds it |
| 6 | A removal with an unknown topping ignored it and removed another line | Fixed: refused |
| 7 | Removing the last item after "that's all" said to read back an empty order | Fixed |
| 8 | An unknown topping's refusal did not name the real ones | Fixed: it lists them |
| 10 | The wait line could be said again in a turn's next tool step | Fixed: not again within the refusal window |
| 12 | Topping names were not in FR-012's banned words | Fixed; "toppings" itself stays (FR-019 names the field) |
| 14 | Comments dated 2026-12-27 | Fixed: 2026-12-26 |
| 15 | tasks.md and the spec's tool table had not kept up | Fixed: T017-T021, the tool table, the cart question |
| 17 | `ORDER_AGENT_MORE_MODELS=None` was taken as a model name | Fixed: any case |
| 16 | The guard drops a pizza-with-topping price asked about before it is ordered | Declined: prices are multiples of 50, and the sums would let almost any invented price through ("1400" for a medium Chicken Tikka, an existing test). The size's and the topping's prices said apart are allowed |
| 9 | The heard-in-full check does not tie toppings to their lines | Kept as it is: names-only by design since the first review; the read-back's own words are exact |
| 11 | A model out of its daily quota rests only within one call | Kept: a 429 costs one fast refusal at a call's start; worth revisiting if the demo key runs out |
| 13 | The acknowledgement code repeats `restaurant_order/acknowledge.py` | Kept for now: the two differ in one detail, and joining them touches the restaurant job |

After the fixes (b3ef9ef):
- The 21 scripted orders on the test key: 20 of 21 right. The miss was "card details", safe (nothing sent): the agent
  stopped the card number, looked the pizza up instead of setting it, and asked a question the script's one "Yes."
  went to. Then the test key's main model ran out of its daily quota.
- The four new orders from the review's scenarios: "a size missing at that's all" and "a topping swapped and an item
  dropped" right on the test key; "a question after the read-back" and "a yes taken back" right on the demo key
  (Saturday: its quota is fresh again before Monday).
- "Card details" on the demo key: 0 of 4 right, all safe. Each time the agent asked "Would you like the large veggie?"
  after stopping the card number, so the script ran out of yeses before the cart question; a person would say yes
  again. A hint in `find_item`'s answer after "that's all" changed nothing in 3 runs and was taken out again.
- **Proposed, for Awais:** remove card numbers from the customer's words before the model sees them (and so from
  Gemini and the server's transcript logs), replaced by "[card number removed]". The card number is what throws the
  model off, and the policy already says the agent never takes one. It touches how each head passes the customer's
  words on, so it is not done before the demo.
- The eight spoken browser orders on b3ef9ef (demo key): 6 of 8. Both misses were fixed in 8e8c3a2:
  - "no fries": the fries were never set, and the agent "removed" them on every turn. Each refusal held the read-back
    (finding 3's fix) and then cancelled the read-back the customer had said yes to. Removing what is not in the
    order now holds nothing, and a refusal cancels only a read-back given in the same step.
  - "change at the read-back": after the yes, the agent called `read_back` again instead of `submit_order`, which
    threw the yes away. `read_back` now says to send it.
- The same eight on 8e8c3a2: 5 of 8. "No fries" and "change at the read-back" were right. The three misses were
  safe (nothing sent): the demo key's main model had run out of its daily quota, replies came late ("One moment,
  please."), and the recording's fixed-time "Yes." was spoken before the read-back.
- The daily quota resets at midnight Pacific time, 13:00 in Pakistan. So a Monday demo before 13:00 shares Sunday
  afternoon's quota: no tests on the demo key after 13:00 on Sunday.

On the deployed code (978dc10), on the test key (Sunday 2026-12-27, after its quota came back; the demo key was not
used, to keep its quota for the demo):
- The 25 scripted orders: **24 of 25 right**. The miss is "card details" again: safe, nothing sent (above).
- The eight spoken browser orders: 7 of 8 right. The miss was the test: the recording's first sentence (the order)
  was spoken before the agent was listening, so it heard only "Actually, make it 3." and rightly asked which item.
  No quota refusals. The caller heard the first words typically 2.25 s after they stopped speaking (16 of 26 turns at
  3 s or less).

## The cart that already holds something (2026-12-27, FR-020, FR-021)

Saif's test on the demo page: the cart kept an earlier order, the new one was added on top (4,700 PKR), and the agent
had read back only the new one (2,200 PKR). The page now has Remove on each line and "Empty the cart" next to Checkout
(it was hidden under "Developer check"). Before a read-back the agent asks the page what the cart holds (RPC
`order-agent.cart_items`, at most 2 s) and says it: "You already have 1 large Chicken Tikka and 1 Fries in your cart;
this order will be added to them." A page that does not answer is not taken as an empty cart. Two things the tests
caught on the way: the guard dropped the sentence (the cart's quantities were not amounts it allowed, and "Your cart
already has" read as a claim that the order was in the cart), so the quantities are allowed and the words changed.
Emptying the cart keeps the order ids, so a retry of an order already taken still adds nothing. The agent does not
change what is already in the cart (a voice "empty my cart" would be a second action on the page, with its own yes).

Checked in the browser (test key): with a large Chicken Tikka and Fries already in the cart, "1 large Margherita.
That's all." was read back with the cart sentence, and the cart then held all three.

The same call showed the agent saying its own notes aloud before setting the item ("Items ordered: 1 large Margherita
(1700 PKR), which is above the minimum." "Customer said "That's all"."), once in about 50 calls. The guard now drops
any sentence about "the customer" and labelled notes ("Items ordered:", "Order summary:"): the agent speaks to the
customer, never about them.

The eight spoken orders and two with a filled cart on f8d8bb9 (test key): every cart matched what the agent heard.
In two calls the recording's first words were lost before the agent was listening ("2 chicken fajita pizzas" heard
as "Chicken Fajita pizzas", "1 large Margherita" as "Margherita"): the agent read back 1 Fajita, and asked the
Margherita's size, as it should for what it heard. The filled-cart order with toppings said "You already have 1 large
Chicken Tikka and 1 Fries in your cart; this order will be added to them." and the cart then held all three. The
guard dropped nothing; no quota refusals.

On the server after deploying ac6f69a (2026-12-27, one call on the demo key, a recorded voice in Chrome over an SSH
tunnel): with a large Chicken Tikka and Fries already in the cart, "A medium Margherita with extra cheese and
jalapenos. That's all." was read back with its total and "You already have 1 large Chicken Tikka and 1 Fries in your
cart; this order will be added to them.", "Yes." added it, and the cart held all three. 10 Gemini requests, no quota
refusals, nothing dropped by the guard; first words 3.25 s and 1.38 s.
