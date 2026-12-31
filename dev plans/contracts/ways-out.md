---
feature: ways out of the site's mail that always work
status: built, waiting for the owner's yes to merge
asked: 2026-12-31, found by a review of review-requests 0.1.0 (#371)
pr: #374 (decision 0159, SPEC 1.22, kernel 0.1.0-dev.27)
---

# Contract: a way out that always works

## 1. Goal

Somebody presses Unsubscribe or Stop in an email the site sent. It works that day and a month later, whatever has been switched on or off since, and nothing already on its way slips out after it.

**Two holes today, both in the kernel:**

- **The link dies with the module.** Switch the newsletter off on Features and every unsubscribe link it ever sent answers "Page not found", the one-click button in Gmail and Apple Mail included. US law (CAN-SPAM) wants a way out to work for 30 days after the email, and Gmail and Yahoo judge a sender by the one-click button.
- **The queue doesn't know.** An email is written, then waits for the worker: seconds as a rule, up to a few tries longer while the mail provider is down. Somebody who presses Stop in that time still gets it.

It covers the newsletter, review requests, guests' replies by email, and every notice of the kernel's own.

## 2. Interfaces

**A route that answers while its module is off:** `kernel.opt_out`, in place of `kernel.public`:

```python
@router.post("/unsubscribe", dependencies=[Depends(opt_out)])
```

It says two things: anyone may call it, and the module's switch doesn't close it. It's for a person's own way out of the site's emails, and nothing else: `tests/test_ways_out.py` holds the whole list.

**A page that opens while its module is off:** the path again in `module.json`'s `routes.while_off`, and `whileOff: true` on the same route in `module.web.ts`:

```json
"routes": { "public": ["/newsletter/confirm", "/newsletter/unsubscribe"], "while_off": ["/newsletter/unsubscribe"] }
```

The start refuses one that isn't also in `routes.public`, or that has a `:name` part. Everything else of the module stays closed: its other pages, its menu entries, its slots and its jobs.

**A last look before an email goes:** `EMAIL_CHECKS` in the module's `emails.py`, by the kind of email:

```python
async def still_wanted(db: AsyncSession, message: email.Message) -> str | None: ...

EMAIL_CHECKS: dict[str, email.Check] = {"campaigns.newsletter": still_wanted}
```

The worker asks it just before each try, on a session of its own, module on or off. None sends the email. One of the module's `EMAIL_SKIPS` stops it for good, and the email log says why: "Not sent on purpose".

| What asks | When it stops an email |
| --- | --- |
| `campaigns.newsletter` | The address has unsubscribed, or was set aside after a bounce or a spam report |
| `review-requests.review_request`, `.review_reminder` | The address is on the Don't ask list, or the owner has switched review requests off since. Then the customer is held, to be asked later |
| `comments.guest_reply` | The guest stopped replies by email |
| Every notice the kernel sends (`comments.reply` and the rest) | The person turned that notice's emails off |

## 3. Data shapes

No table and no migration. `email.Ended.state` gains `skipped`, whose `reason` is the check's word, and so does `email.Standing`. A stopped email's job ends as done, never as failed, and its sealed words are wiped with it. `mail_log_mail` already has a standing for "Not sent on purpose".

## 4. Dependencies

The kernel only. The three modules need the kernel build this lands in.

## 5. Test scenarios

- With each module switched off: its one-click address answers and takes the person off; its page opens from the server and in the app; its other routes and pages are still a 404.
- `MODULES` leaving a module out is the same as its switch.
- Unsubscribe, stop or turn a notice off between the queueing and the send: nothing goes, the log says why, and System shows no failed job.
- A failed email tried again by staff after the person left: nothing goes.
- A check that raises holds the email for its next try. It never sends unchecked.
- The start refuses a check for another module's kind or for a notice, a `while_off` path that isn't public, and an `opt_out` route with a second access mark.

## 6. Edge cases

- **Pressed at the very moment it's handed over:** it goes. No sender can call that back.
- **The module taken out of the site's code:** its routes and checks are gone with it, as is the data they'd write. Take a module that sends mail out 30 days after its last email.
- **Emails about something the person did** (a receipt, a download, a sign-in link) have no way out and no check.

## 7. Choices that are easy to change later

- **Each module marks its own way out,** rather than the kernel guessing from the word "unsubscribe" in an address.
- **The email is stopped at the send, not pulled from the queue.** The queue's words are sealed, so the kernel can't see whose they are without keeping a second list of addresses. One question at the last moment also covers a retry days later.
- **Nothing new on a page.** The Features switch works as it did; only the way out stays open.
