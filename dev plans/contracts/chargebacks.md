---
feature: chargebacks 0.1.0, when a buyer's bank takes a payment back
status: built to; the owner reviews it with its pull request
approved: 2026-12-30, the owner rated the module Must; the choices below are this contract's own (§8)
plan: docs/plans/module-roadmap.md, wave 2a, ahead of its wave
---

# Contract: `chargebacks`

## 1. Goal

A buyer tells their bank they want the money back, and the bank takes it. Today the site never hears: the buyer keeps the download or the license, and the owner finds out from Stripe's email, with days to answer and nothing gathered.

After this:

- what was bought closes by itself the moment the bank asks, and opens again by itself if the owner wins;
- an owner opens one page and sees what the bank wants, by when it has to be answered, and the proof the site already holds: what was sold, when it was paid, shipped or downloaded, and what the buyer agreed to;
- one button puts that proof on the dispute in Stripe, as a draft. The owner reads it there and sends it.

**The words.** The page says "chargeback" once, in its name, and "the bank" from then on. An inquiry, the bank only asking, with no money taken, is said to be that.

## 2. What closes, without the module `chargebacks` too

This half is a hole in what's built, so every site that sells gets it with an update.

**payments** (0.1.12, additions alone) hears three more of Stripe's notices: `charge.dispute.created`, `charge.dispute.updated` and `charge.dispute.closed`. Each says the whole dispute and is signed, so the notice itself is believed and nothing is read back: no new permission on the owner's key. The newest by Stripe's own time wins, since notices come in any order.

| Stripe's status | The site's state | What was bought |
| --- | --- | --- |
| `warning_needs_response`, `warning_under_review` | `inquiry`: the bank asks, no money taken | Stays open |
| `needs_response`, `under_review` and the two `appeal_` ones | `open`: the money is taken while they decide | **Closed** |
| `lost` | `lost` | **Stays closed** |
| `won` | `won` | Opens again |
| `warning_closed`, `prevented` | `over` | Open |

- A payment may have several. What was bought is closed while any is `open` or `lost`.
- Stripe's rare "late win", `lost` and then `won`, opens it again, which is why nothing is ever revoked or deleted here.
- **`payments.dispute.changed`** v1 `{dispute_id, checkout_id, purpose, state, held}`, when the state or the closing changes.
- **`payments.public`** gains `held(db, checkout_id)`, what a seller asks; `waiting(db)` and `answered(db, after=, limit=)`, the list's two halves; `dispute(db, id)`; `disputed_by(db, user_id)`, for an export and an erase; `let_go(db, id, by=)`; `answer(db, id, evidence, by=)`, with `EVIDENCE` the fields it takes; `unheard(db)`, the notices Stripe doesn't send; and `money(amount, currency)`, which licensing had.
- `refund` answers 409 `payments.disputed` while the bank holds the money: Stripe refuses it, and paying a buyer twice is the thing to avoid. An inquiry may still be refunded, which often ends it.
- The page's Check names the three when the endpoint in Stripe doesn't send them, as it does for any other.

**shop** (0.1.17): an order held says so on Orders and doesn't ship (409 `shop.held`). It emits `shop.order.held` v1 `{order_id, held}`. **downloads** (0.1.14) hears it: a held purchase's links answer 409 `downloads.held`, in the account and by the mailed key, and staff see "On hold". **licensing** (0.1.7): a held license's files answer 409 `licensing.held`, and its public check page says it's on hold. An exclusive's beat stays off the site.

**Once it's lost,** Orders says that and not "On hold" (shop 0.1.18): "Chargeback lost", and "Not shipped" or "Withdrawn". `payments.public`'s `lost(db, checkout_ids)` (0.1.13) tells it from one the bank is still deciding. What's closed stays closed: only the words differ.

Since decision 0164 the other two say it as well, to staff and to the buyer. shop (0.1.19) gives `lost` beside `held` on a buyer's order, and `shop.order.held` is v2 `{order_id, held, lost}`, said again when the bank decides for the buyer. downloads (0.1.17) keeps it beside the hold. licensing (0.1.8) asks `payments.public`. Staff read "Chargeback lost" in all three. A refusal is the same 409, with `lost` in it. A license's public page says what it says of a refunded one, "Not valid": anyone may read it, and which of the two it was is the buyer's business.

**What the buyer reads** is the same three times: "Your bank is looking into this payment, so this is on hold. If that's a mistake, tell your bank or write to us." Once it's lost: "Your bank gave you this payment back, so this is closed. If that's a mistake, write to us."

## 3. The proof: a hook in the kernel

`shop`, `downloads` and `licensing` each know a part, and none may import the others. So hook 16, `proof.py`'s `PROOF`, `async (db, purpose) -> proof.Proof | None`: what a module knows of the sale `purpose` names (`shop.order:<id>`). `proof.about(db, purpose)` asks each module that's on, one at a time, and leaves out one that fails.

A `Proof`: `sold` (what it was, in words), `delivered` (facts with times: "Order 1004 paid", "The parcel was sent"), `used` ("The link to download Mix.wav was asked for and given 3 times, the last"), `agreed` (what the buyer accepted and when), `gaps` (what the site hasn't done yet, for the owner and never the bank), the parcel's carrier, tracking number, day and address, `ip` (where the buyer bought it from) `link` (the sale's page in the admin) and `buyer` (whose it is, to find a person's own again for an export or an erase, never for the bank). It says no more than the site recorded: a link that was given isn't a file that was downloaded, and an email that was queued isn't one that was sent.

SPEC 1.27 (4, 6 and 7), decision 0153, kernel `0.1.0-dev.32`.

## 4. The module `chargebacks` 0.1.0

Requires `payments`. **Marketplace › Chargebacks**, `/admin/chargebacks`, for the owner (`chargebacks.dispute.manage`, granted to no role, as payments' is).

- **The list:** the ones to answer first, the soonest deadline at the top. A row says the amount, what the bank says ("They say it wasn't them"), what was bought, when to answer by, and how it stands.
- **One opened:** what the bank says in plain words and what usually answers it; the deadline; what's on hold; the proof the site holds, each part shown as it will be sent; a box for the owner's own words; then **Put this in Stripe** and **Open it in Stripe**. It has an address of its own, `/admin/chargebacks/<id>`.
- **Put this in Stripe** stages it (`submit: false`): "Staged evidence is visible in the API and Dashboard". It's never sent from here: "You can send your initial response only once", so the last press is the owner's, in Stripe, after reading it. It can be put again until then.
- That needs the owner's key to have Disputes: Write. Without it the page says how to give it, and **Copy it all** works anyway.
- **Open it again** gives them back what they bought: a chargeback over one thing of five, or one settled between people. It asks first.
- **Told:** in the admin's notices when the bank asks, again three days before the deadline while nothing has been sent, and when it's decided. A danger on the Dashboard while one waits for an answer.
- **When Stripe isn't telling the site:** a setup step, "Let Stripe tell this site about chargebacks", until the endpoint sends the three notices. It names them. Asked of Stripe once a day and when the page is opened.

| Route, under `/api/chargebacks/admin` | |
| --- | --- |
| `GET /disputes?cursor=`, `GET /disputes/{id}` | The list; one, with its proof |
| `PUT /disputes/{id}/words` `{words, version}` | The owner's own words, kept |
| `POST /disputes/{id}/stage` `{version}` | Into Stripe, as a draft, with the words the page shows |
| `POST /disputes/{id}/reopen` | What was bought, open again |
| `GET /telling`, `POST /check` | Whether Stripe sends the three, as last asked; asked now |

## 5. Data

- `payments_dispute` (payments): Stripe's id, the checkout, amount, currency, reason, status, state, when to answer by, the time of the newest notice, when it was let go and by whom. No name, no address.
- `shop_order.held_at`, `downloads_hold` (source, held, as of when, and lost since downloads 0.1.17), `licensing_license.held_at`.
- `chargebacks_case`: the owner's words and their version, what was bought in a line, whose sale it was, when it was put in Stripe and with which words, what the owner was last told and when they were reminded. `chargebacks_state`: when Stripe was last seen to send the three.
- **Export and erase:** a dispute has no person on it but through its checkout, which payments already forgets, and payments knows a buyer by their account alone. So the case keeps whose sale it was, as its seller had it, and a guest's is found by the address they bought with. The owner's words may name them: both go when that person is erased.

## 6. Limits

- Files (a picture of a signature, a PDF) aren't put in Stripe from here: they're added there.
- Nothing decides whether to fight: small ones may cost more than they're worth, since Stripe charges a fee to answer by hand, returned on a win. The page says so.
- A sale made before this update has its proof too. A dispute opened before it isn't here until Stripe's next notice about it.
- A chargeback lost before downloads 0.1.17 goes on saying On hold on Downloads, unless the bank changes its mind: payments tells of a change only, so another notice that says "lost" changes nothing. Orders and Licenses sold say it was lost at once.
- Card payments alone, as payments takes.
- An order lost before it shipped keeps its stock taken: put it back by hand.
- downloads keeps how many times a file's link was given and when last, not each time and address, nor whether the file then came down. shop knows its receipt was queued, not that it arrived.
- A site without this module isn't told on its Dashboard. What was bought closes all the same, and Stripe emails the owner.
- What was put in Stripe stays there after an erase here.

## 7. Verify

- payments: each status to its state; notices out of order and twice; two disputes on one payment; opened as `lost`; a late win; a payment that isn't this site's; a refund refused while held.
- Each seller: closed on `open`, still closed on `lost`, open on `won`, whatever order they're heard in; what's not disputed untouched.
- The hook: a module that fails is left out; a purpose nobody knows is empty.
- chargebacks: what is staged is what was shown; never `submit: true`, held by a test on every request the fake Stripe is sent; a key without the permission; the deadline's reminder once; permissions.
- Playwright: an order paid, downloaded, disputed, closed to the buyer, put in Stripe, won, open again; the page in both themes at 1440 and 390, axe.
- No real order and no real dispute: Stripe is the harness's.

## 8. The choices made here, easy to change later

1. **What was bought closes at once,** not when the bank decides. That's 60 to 75 days of a download nobody paid for. A buyer whose bank made a mistake waits.
2. **The site never sends the answer.** It fills it in; the owner sends it in Stripe.
3. **An inquiry closes nothing.** No money has been taken, and refunding or answering it often ends it.
4. **Lost isn't revoked,** only kept closed, since a bank can change its mind.
5. **The owner's alone,** like Payments: it's money and buyers' addresses.
