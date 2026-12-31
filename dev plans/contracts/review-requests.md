---
feature: The review-requests module, an email that asks a customer for a review a few days after the work is done, sent to nobody until the site's owner switches it on
status: built on its recommended answers (§8), each easy to change before a site counts on it
approved: the module, by the owner, 2026-12-29 (rated Must) and 2026-12-30 ("get as much done on MechFrame itself"), with one condition: nothing goes out until a site's owner has switched it on; the calls in §8 are this contract's own
plan: `docs/plans/module-roadmap.md`, wave 3b, brought forward without `google-business`
pr: one, its number read from GitHub after the push; decision 0152; migration `review_requests_0001`; no change to SPEC or the kernel
---

# Contract: `review-requests`

## 1. Goal

Most happy customers never think of leaving a review, and most small businesses forget to ask. Staff add a customer once the work is done. A few days later the customer gets one short email with a link to the business's Google reviews, and, where the owner wants it, one reminder. That's all it does.

**It mails people who never signed up for anything, so it's built to be hard to misuse:**
- It sends nothing until the owner switches it on, and only the owner's role can.
- Everybody gets the same words and the same link. Nobody is asked first how it went, so unhappy customers aren't steered away from the public page.
- Nobody is asked twice within 180 days, and whoever presses Stop is never asked again.

**Next to the modules already here:** `campaigns` writes to people who asked for news. The kernel's notifications write to people with an account, about what they did. `mail-log` shows what became of these emails, as of every other.

## 2. The rules it's built on

Read 2026-12-30:

| Who | What they say | What the module does |
|---|---|---|
| [Google](https://support.google.com/contributionpolicy/answer/7400114) | A business may ask for a review of a genuine experience. It may not pay for one, discourage negative ones, "selectively solicit positive reviews", or ask for particular content | One email for everybody, with no question before the link; the default words ask for "good or bad"; Settings says what the owner's own words mustn't do |
| [The FTC](https://www.ftc.gov/business-guidance/resources/consumer-reviews-testimonials-rule-questions-answers) (16 CFR 465) | Pay for a review may never hang on what it says; asking only customers thought to be happy "could violate the FTC Act" | The same |
| [CAN-SPAM](https://www.ftc.gov/business-guidance/resources/can-spam-act-compliance-guide-business) | A commercial email carries a postal address and a way out that works for 30 days, on one page, honored within 10 business days | Taken as commercial, to be safe: no sending without a postal address; Stop works at once, for good, with no sign-in, and while the module is switched off (decision 0159) |
| [Yelp](https://www.yelp-support.com/article/Don-t-Ask-for-Reviews?l=en_US) | Don't ask at all; asking may hurt the rating | A Yelp link is refused, with the reason |
| RFC 8058 | One-click unsubscribe takes two headers and a POST | Both headers are on every ask and reminder |

## 3. Interfaces

### The states of a request

`waiting` → `asked` → `reviewed` | `stopped`, and `held`.

| State | Means | How it's left |
|---|---|---|
| `waiting` | Its day hasn't come | On its day the job asks; or Ask now; or staff remove it |
| `held` | Its day passed while nothing could be sent | Only staff can ask: Ask now, or Ask them all |
| `asked` | The email went out | They're reminded once, if reminders are on; staff mark it reviewed |
| `reviewed` | Staff saw their review | No reminder |
| `stopped` | They pressed Stop, marked it as spam, or their address doesn't work | Never. One still to be asked is deleted instead: its address is on the don't-ask list, and nothing else is worth keeping |

**Fields:** `name` (1 to 100), `email`, `about` ("Kitchen repaint", 120 at most, or empty), `done_on` (the day the work was done, no later than today and no more than a year back), `due_on`, `asked_at`, `remind_on`, `reminded_at`, `problem` (one of the kernel's reasons an email failed, or none), `source` (`staff`, or the module that asked), `version`.

`due_on` is `wait_days` after `done_on`, and never sooner than the day after the request was added, so a typing mistake can be put right. Ask now is for someone who shouldn't wait.

### The switch

`on` is a setting saved only by the module's own route (`OWN_ROUTE`, decision 0086), for `review-requests.sending.switch`, which no role but the owner's holds until it's given one. It starts off. Switching on is refused (409 `review-requests.not_ready`, naming what's missing) until there's a Google link or another one, a postal address, and mail that goes out.

**Whatever came due while nothing could go is held, never sent by itself:**
- switching on holds every request whose day has passed, and drops every reminder whose day has;
- the job holds any request more than 3 days late, for a site whose worker, mail or module was off;
- switching off also stops an email still in the site's mail queue: it's looked at once more just before it goes (decision 0159). Its customer is held, as one never asked, and a reminder is let go;
- a restored site (hook 13) is switched off, and everyone still waiting is held, since the copy may have forgotten that they were asked, or that they pressed Stop.

### Settings (`review-requests`, in Settings › Review requests)

| Key | Default | What it is |
|---|---|---|
| `on` | off | The switch; its own route only |
| `google_link` | empty | The link Google gives under Read Reviews, Get more reviews |
| `other_name`, `other_link` | empty | One other place, such as Facebook or Tripadvisor; not Yelp. With no name, the button says the link's own address |
| `subject` | "How did it go?" | One line; `${name}` and `${site_name}` |
| `message` | a few plain sentences | 2,000 at most; the same two, and blank lines between paragraphs |
| `postal_address` | empty | Under every email |
| `wait_days` | 3 | 0 to 60 days after the work was done |
| `send_hour` | 15 | The hour, in UTC, asking starts each day, and for the 8 hours after it, so nothing goes at night; the form shows it in the reader's own time |
| `remind` | off | One reminder, its words fixed in the code |
| `remind_days` | 7 | 3 to 30 days after the ask |
| `per_day` | 50 | 1 to 500 emails in any 24 hours |

### HTTP (`/api/review-requests`)

Public: `GET /stop?token=` answers `{email_hint, stopped}` and changes nothing; `POST /stop?token=` is the page's button, and answers the same the second time. `POST /webhooks/stop?token=` is a mail app's one click, 204: the kernel lets another site's POST through only under `/webhooks/`. 404 `review-requests.unknown_link`.

Admin, for `review-requests.request.manage` (admin):
- `GET /admin/overview` → whether it's on, what's missing, the counts, and the email as it would go to a made-up customer.
- `GET /admin/requests?tab=to-ask|asked&cursor=&limit=`, those to ask with the next to go first, those asked newest first; `POST /admin/requests` → 201.
- `PATCH /admin/requests/{id}` `{version, …}` and `DELETE …/{id}`, while it's waiting or held. An asked one's DELETE forgets the person's details and keeps the address on the don't-ask list.
- `POST …/{id}/ask` (Ask now) and `POST /admin/held/ask` (Ask them all: they wait again, `per_day` to a day from today). 409 `review-requests.off` while it's off.
- `POST …/{id}/reviewed` `{reviewed}`, which also takes the mark off.
- `GET`, `POST /admin/stopped` and `DELETE /admin/stopped/{id}`: the don't-ask list, one put there by hand, and one of those taken off again. What a person or their mail server did stays.
- `POST /admin/test` → one to the signed-in person's own address, marked [Test], also while it's off. 10 an hour.
- `PUT /admin/switch` `{on}`, for `review-requests.sending.switch`.

Adding someone asked within 180 days, already waiting, or on the don't-ask list is a 422 on `email` that says which and when.

### For other modules (`review_requests.public`)

`await ask(db, source="booking", key=str(booking.id), name=, email=, about=, done_on=)` → whether a request was added, in the caller's transaction. It's the same request staff add. The same `source` and `key` twice is one request, and someone who can't be asked is `False`, never an error. It adds while the switch is off too: those are held if their day passes.

### Pages

- `/admin/review-requests` (Content › Review requests): the switch and what's missing; To ask, Asked and Don't ask; and The email, as it will look, with Send me a test.
- `/review-requests/stop`: one button, no sign-in, `noindex`.

## 4. Sending

`review-requests.send`, every 15 minutes, under an advisory lock, does nothing unless it's on, complete, and mail goes out. From `send_hour`, for 8 hours, it takes the requests due, oldest first, with `SKIP LOCKED`, `per_day` in 24 hours, reminders after asks. A run sends up to 10, or more when `per_day` needs it to go within the first 4 hours, so a day always gets through what's due on it. Each one is checked against the don't-ask list and the 180 days again, then its email is queued in the transaction that marks it asked: a run that dies sends nothing, and a second run finds nothing left to send.

The module watches its own emails (hook 14): one that fails shows its reason on the request; an address that doesn't exist or bounces, or a person who marks it as spam, goes on the don't-ask list. A bounce reported before the send was written down is looked at again a minute later.

Opens and clicks aren't tracked. Whether someone left a review is what staff mark, since Google doesn't say who did.

## 5. Data

- `review_requests_request`: the fields above; one waiting or held request an address (partial unique index); `(source, key)` unique.
- `review_requests_stopped`: `email_normal`, why (`asked`, `staff`, `bounced`, `complained`), since.

Requests go 24 months after they were asked, or after their day if nobody ever asked. The don't-ask list stays.

One that staff remove after it was asked keeps its address and when that was (state `removed`, in no list), and loses the name and the work: the Stop link in the email has to go on working, and the 180 days have to hold if staff take the address off the list again.

Export lists a person's requests and whether they're on the list. Erase deletes the requests and keeps the address on the list: the one thing it must remember.

## 6. Acceptance

1. On a new site, with everything filled in and a request due, a run sends nothing. After the owner's switch, a request due that day goes, and one whose day had passed doesn't.
2. An admin without the owner's permission can't switch it on, by its route or by the Settings form.
3. Two runs at once send one email a person.
4. Stop: the GET changes nothing; the POST, by the page or by a mail app's one click, stops the reminder and every later request, from staff and from modules, also once staff have removed the customer. An email already in the mail queue is dropped (decision 0159).
5. A restored site is off, and nobody waiting is asked by itself.
6. Everybody's email is the same but for the name, what it was for and the way out.
7. The page works at 390 pixels and by keyboard, with axe clean, in Machined Light and Vibrant Mindz.

## 7. Not in it

A star question first (that's what Google and the FTC mean by selecting), rewards, text messages (`sms`), reading reviews back from Google (`google-business`), asking by itself when an order ships or a booking ends (each module's own change, through `ask`), and adding a file of past customers.

## 8. Calls made, and what each costs to change

| Call | Why | To change it |
|---|---|---|
| Staff add each customer | No module here knows when work is done yet | `booking` or `shop` calls `ask` |
| 3 days after, no reminder | The least mail that does the job | Settings |
| 180 days between asks | A regular customer would be asked after every visit | One constant |
| The owner alone switches it on | The owner's own condition | Give a role the permission |
| Under Content, next to Newsletter | The two are used by the same people | One line of `module.web.ts` |
| One other place besides Google | Each extra button takes from the first | Two settings more |
