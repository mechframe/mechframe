# review-requests

One short email asking a customer for a review a few days after the work is done, with a link to the business's Google reviews. **It sends nothing until the site's owner switches it on.** The contract is `dev plans/contracts/review-requests.md` (decision 0152).

## What it does

**Staff add a customer** once the work is done: a name, an email, what was done and the day it was finished. Three days later (`wait_days`) the customer gets one email. If the owner wants it, they get one reminder a week after that. That's all it ever sends.

**Off until the owner says so.** The switch is on the module's own page, needs a permission only the owner's role holds, and can't be reached from the Settings form or by saving settings through the API. It can't be switched on without a review link, a postal address and mail that goes out. The question before it says how many people will be emailed.

**Nobody is emailed by surprise.** Customers can be added while it's off. One whose day passes before it's on is held, and a person decides: Ask now, Ask them all, or Remove. The same goes for a day that passed more than three days ago while the site's mail or worker was down (up to three days late still goes by itself), and for everyone still waiting after a restore, which also switches it off.

**Off means off** (0.1.1). An email still in the site's mail queue when the owner switches it off isn't sent, and that customer is held, to be asked later. A reminder is let go.

**Everyone gets the same email.** Nobody is asked first how it went, and there's nowhere to write down who was unhappy. Google takes down reviews asked for only from happy customers, and the FTC says asking only them can break US law. A Yelp link is refused, since Yelp marks a business down for asking.

**Stop means stop.** Every email has a Stop link that needs no sign-in, and the headers that give mail apps their own one-click Unsubscribe. Whoever presses either is never asked again, by staff or by another module, also once staff have removed them from the list. An address that doesn't work, or a person who marks the email as spam, goes on the same Don't ask list, and so can someone who says so by phone.

**Nobody is asked twice within 180 days,** and an address waits in the list only once.

**Nothing is tracked:** no opens, no clicks. The site can't see who left a review, so staff mark the ones they spot, and those get no reminder.

## Use when / avoid when

- Use when: a business wants more reviews on Google, or on one other place, from customers whose work is done.
- Use when: staff can say who the customer was and when the job ended, or another module can.
- Avoid when: people asked for the site's news. That's `campaigns`.
- Avoid when: reviews should be written and shown on the site itself. No module does that yet.
- Avoid when: you want to ask how it went first and send only the happy ones to Google. It won't do that.
- Avoid when: the reviews are wanted on Yelp.

## What it adds

- **Public routes,** under `/api/review-requests`: `GET /stop` and `POST /stop` (`?token=`, answering `{email_hint, stopped}`; the GET changes nothing), and `POST /webhooks/stop`, a mail app's one click (204, from any site). Refusal: `review-requests.unknown_link` (404).
- **Staff's routes,** under `/api/review-requests/admin`, for `review-requests.request.manage`: `GET /overview`; `GET` (`tab=to-ask|asked`, `cursor`, `limit`) and `POST /requests`, `PATCH` and `DELETE /requests/{id}`, `POST /requests/{id}/ask` and `/reviewed`; `POST /held/ask`; `GET` and `POST /stopped`, `DELETE /stopped/{id}`; `POST /test` (10 an hour, to the signed-in person's own address). `PUT /switch` needs `review-requests.sending.switch`. Refusals: `review-requests.not_found` (404), and `not_ready`, `off`, `already_asked`, `asked_lately`, `not_asked`, `stopped`, `changed` and `not_yours` (409).
- **Permissions:** `review-requests.request.manage`, an admin's to start with, and `review-requests.sending.switch`, **the owner's alone** until a role is given it on Roles.
- **Tables:** `review_requests_request` and `review_requests_stopped` (migration `review_requests_0001`, branch `review-requests`).
- **Jobs:** `review-requests.send` (every 15 minutes; it does nothing while it's off), `review-requests.prune` (04:20 UTC), and `review-requests.outcome`, which looks again a minute later at a bounce the provider reported before the send was written down.
- **Emails:** `review-requests.review_request`, `review-requests.review_reminder` and `review-requests.review_request_test`. One let go at the last moment shows in the email log with why: "This address is on the don't-ask list." or "They were asked less than 180 days ago."
- **Pages:** `/admin/review-requests` (Content › Review requests: To ask, Asked, Don't ask, The email), Settings › Review requests, and `/review-requests/stop`, `noindex`.
- **Dashboard:** the setup step "Ask customers for reviews" for the owner; a warning while it's on and something it needs is missing; a note while customers are held. None names a person.
- **Audit log:** the switch, each customer added, changed, asked, marked and removed, and the Don't ask list by hand. An address is never written there.
- **Export and erase:** a person's export has their requests and whether they're on the Don't ask list. Erasing them deletes the requests and keeps the address on the list, the one thing it has to remember.
- **Removing a customer:** one not asked yet is gone. One already asked has their name and the work forgotten, and their address goes on the Don't ask list. The address and the day they were asked stay until the request would have been pruned, so the Stop link in the email they have still works, and taking the address off the list again can't have them asked twice within 180 days.

## Settings and env vars

| Setting | Default | |
| --- | --- | --- |
| `on` | off | Saved only by the switch on the module's page |
| `google_link` | empty | The link Google gives a business to share for reviews |
| `other_link`, `other_name` | empty | One other place, and what its button calls it. With no name, the link's own address is used |
| `subject` | "How did it go?" | `${name}` and `${site_name}` are filled in |
| `message` | three plain sentences | The same two; an empty line between paragraphs |
| `postal_address` | empty | Under every email (US law; a P.O. box will do) |
| `wait_days` | 3 (0 to 60) | Days after the work was done |
| `send_hour` | 15 (0 to 23) | The hour, in UTC, the day's emails start going. They go within the next 8 hours, and the form shows the hour by the reader's own clock |
| `remind` | off | One reminder |
| `remind_days` | 7 (3 to 30) | Days after the first email |
| `per_day` | 50 (1 to 500) | The most emails in any 24 hours. The rest wait for the next day |

No variables of its own. The site's mail variables are the kernel's, and the site's worker has to run.

## Install notes

`mechframe add review-requests`, migrate, deploy. Nothing goes out. It needs the kernel at `0.1.0-dev.31`.

1. In Settings › Review requests, paste the Google link: signed in to Google with the business's account, search for the business, then Read reviews, then Get more reviews.
2. Fill in the postal address, and read the email's words. Leave out anything given in return for a review, and don't ask for a good one.
3. On Content › Review requests, The email, press Send me a test.
4. The owner switches it on.

Say in the site's privacy page that customers' names and addresses are kept for this: for 24 months after they're asked, or after the day they were due to be, if nobody ever asked them. The address of anyone on the Don't ask list is kept for good, so they're never asked again.

## Extension points

**Another module asks** through `public.py`, once it lists `review-requests` in `requires.modules`:

```python
from review_requests import public as review_requests

await review_requests.ask(
    db, source="booking", key=str(booking.id),
    name=booking.name, email=booking.email, about=booking.service, done_on=booking.day,
)
```

It's the request staff would have added, in the caller's transaction, under the same rules and the same switch. The same `source` and `key` twice is one request. Someone who can't be asked is `False`, never an error, so it can't undo a booking or an order.

`public.ts` offers nothing.

## Known limits

- Switch review requests off on its own page a few minutes before switching the whole module off on Features. An email dropped while the module is off can't be written down: its customer shows as asked, though nothing went, and isn't asked again for 180 days. With the reminder on, they still get that one if both are switched on again before its day.
- Somebody has to add each customer until a module that knows when work is done calls `ask`. A file of past customers can't be added, on purpose.
- `send_hour` is UTC's, since a site has no time zone of its own, so the hour moves by one when the clocks change.
- It can't tell who left a review, and doesn't read reviews back from Google.
- The reminder's words are fixed in the code. Only the first email's are yours to change.
- Stop always works: the link, its page and a mail app's one click answer while the module is switched off (0.1.1, decision 0159), and an email still in the mail queue is dropped. Only taking the module out of the site's code ends them, so leave it in, switched off, for 30 days after the last email: US law wants the way out to work that long.
- The Stop links are sealed with `ENCRYPTION_KEYS`. Keep an old key there for 30 days after putting a new one in front.
- An email the mail server refuses for the site's own reasons, such as a wrong key, marks the customer as asked, with why. Put the mail right first with Send me a test.
- Past customers whose work ended more than a year ago can't be added.
- Someone whose account and data are erased no longer counts in that day's `per_day`, so one more email may go that day in their place.
- By text message is for an `sms` module.

## Source and license

New code for MechFrame, written to `dev plans/contracts/review-requests.md`. The owner's code, proprietary (decision 0008). No new package.
