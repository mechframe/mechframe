# chargebacks

When a buyer tells their bank they want a payment back: what the bank wants, by when, and the proof the site holds, put in Stripe as a draft for the owner to read and send. The contract is `dev plans/contracts/chargebacks.md`, and decision 0153 says why.

## What it does

**What was bought closes without this module.** Payments hears the bank through Stripe, and shop, downloads and licensing close what that payment bought, then open it again if the bank decides for the owner. That comes with their own updates. This module is what the owner sees and does about it.

**The list,** Marketplace › Chargebacks (`/admin/chargebacks`): the ones the bank waits on first, the soonest deadline at the top. Each says the amount, what the bank says ("They say it wasn't them"), what was bought, and how it stands.

| It says | When |
| --- | --- |
| The bank is asking | It wants to know more, and has taken no money. Nothing closes. A refund often ends it |
| Waiting for your answer | It took the money back. What was bought is closed to the buyer |
| The bank is deciding | It has the answer, and still has the money |
| You won | What was bought is open again |
| The buyer got it back | What was bought stays closed |
| Closed, nothing taken | The bank's question ended |

**One opened** (`/admin/chargebacks/<id>`): what the bank is really asking and what usually answers it, in plain words; the day to answer by; the proof, each part as it will be sent; what the site hasn't done yet, such as a parcel not sent, which the bank is never told; and a box for the owner's own words.

- **Put this in Stripe** fills in the bank's form there, as a draft. **It's never sent from here:** a bank reads one answer to a chargeback and there's no second try, so a person reads it in Stripe and sends it. Until then it can be put there again.
- **Copy it all** works without Stripe's say.
- **Open it again** gives back what they bought whatever the bank says, for one settled between people. It asks first.

**The owner is told** when a bank asks or takes money, three days before it stops waiting while nothing was sent, and when it decides. While one waits, the Dashboard says so in red.

**Stripe has to send three more notices** for any of this. Until it does, the page and the Dashboard's Set up card say which, and where to add them. Asked once a day, and when the page is opened.

## Use when / avoid when

- Use when: the site takes payments, and the owner wants to know in time when a bank takes one back.
- Use when: it sells downloads or licenses, where the proof is what was opened and when.
- Use when: whoever runs the shop has never answered a bank before.
- Avoid when: payments aren't taken through `payments`. The bank is heard through that.
- Avoid when: all you want is what was bought to close by itself. That needs no module.
- Avoid when: you want answers sent to banks for you. This fills them in, and a person sends them.

## What it adds

- **Routes**, under `/api/chargebacks/admin`, all for `chargebacks.dispute.manage`: `GET /disputes` (`cursor`; 50 a page), `GET /disputes/{id}`, `PUT /disputes/{id}/words` `{words, version}`, `POST /disputes/{id}/stage` `{version}`, `POST /disputes/{id}/reopen`, `GET /telling` and `POST /check`. The ones that call Stripe are limited to 30 every 10 minutes for each account. Refusals: `chargebacks.changed` and `chargebacks.nothing_to_put` (409), and payments' `payments.dispute_not_found` (404), `payments.not_answerable`, `payments.key_lacks_disputes`, `payments.not_held` (409) and `payments.stripe_failed` (502).
- **Tables:** `chargebacks_case` and `chargebacks_state` (migration `chargebacks_0001`, branch `chargebacks`). The disputes themselves are payments'.
- **Permissions:** `chargebacks.dispute.manage`, given to no role, as payments' own is: it shows buyers' names and addresses. The owner holds it.
- **Notifications** and their emails: `chargebacks.asked`, `chargebacks.due_soon` and `chargebacks.decided`, for whoever holds the permission.
- **Jobs:** `chargebacks.watch` (15:10 UTC): the reminders, and whether Stripe still sends the three notices.
- **Dashboard:** a danger while a bank waits for an answer, and the setup step "Let Stripe tell this site about chargebacks".
- **Audit log:** `chargebacks.dispute.reopened`; payments writes down each change, each draft and each one let go.
- **Admin pages:** `/admin/chargebacks` and `/admin/chargebacks/:id`, Chargebacks under the sidebar's Marketplace (slot `nav.admin`). No public or account pages.
- **Events:** it hears `payments.dispute.changed`, and sends none.
- **Export and erase:** an export has a person's chargebacks and what the owner wrote about them. An erase takes the owner's words, which may name them, and whose sale it was. A guest's is found by the address they bought with, once an account has confirmed it.

## Settings and env vars

None of its own.

## Install notes

`mechframe upgrade kernel` and `mechframe upgrade payments` first (it needs `0.1.0-dev.32` and 0.1.12), and shop, downloads and licensing if the site has them, or what was bought stays open. Then `mechframe add chargebacks`, migrate and deploy. In Stripe:

1. Under Developers › Webhooks, open this site's endpoint and add `charge.dispute.created`, `charge.dispute.updated` and `charge.dispute.closed`. The page says when they're on.
2. To let **Put this in Stripe** work, edit the restricted key and set Disputes to Write. Without it, Copy it all and paste.

To try it, use a test key and pay with one of Stripe's [dispute test cards](https://docs.stripe.com/testing#disputes): it's disputed as soon as it's paid.

## Extension points

- **Another module's proof:** `proof.py`'s `PROOF` (the kernel's hook 16), what it recorded of a sale by its `purpose`. shop, downloads and licensing give theirs; this module names none of them.
- **Another seller** hears `payments.dispute.changed` and asks `payments.public.held`.
- `reasons.py` has what each of Stripe's reasons means and what answers it.
- It has no `public.py`: whoever wants the disputes reads `payments.public`.

## Known limits

- Files (a signature's picture, a PDF) aren't put in Stripe from here. Add them there.
- It doesn't say whether to fight one. Stripe charges a fee to answer, returned on a win, so a small one may cost more than it's worth.
- A chargeback opened before Stripe sent the three notices isn't here until Stripe's next notice about it.
- downloads keeps how many times a file's link was given and when last, not each one's own time and address, nor whether the file then came down, so that's all it can show. shop knows its receipt was queued, not that it arrived.
- An order the bank gave to the buyer before it shipped keeps its stock taken. Put it back by hand.
- What was put in Stripe stays there after a person is erased here.
- The owner's own words are at most 8,000 characters, and Stripe's own wording for each reason is in English.
- Card payments alone, as payments takes.

## Source and license

New code for MechFrame, written to `dev plans/contracts/chargebacks.md`. The owner's code, proprietary (decision 0008). No new package. What each reason means and what answers it is this module's own wording, after Stripe's guide (https://docs.stripe.com/disputes/categories).
