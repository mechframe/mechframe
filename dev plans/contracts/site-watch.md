---
feature: site-watch 0.1.0, a site used as a visitor would, and its owner told when something on it breaks
status: built, 2027-01-01, as it stands here; the owner reviews it with its pull request
approved: 2026-12-30, the owner rated the module Must; 2027-01-01, picked to be built next. The choices below are this contract's own (§8)
plan: docs/plans/module-roadmap.md, Care, 3rd overall
---

# Contract: `site-watch`

## 1. Goal

The owner hears that something on one of their sites broke before a customer does. Every five minutes the watcher opens each site's pages as a visitor would. Every hour it tries the forms and the checkout, with nothing kept. It says what broke, in words, by email, and says when it works again.

**It runs on another site than the one it watches,** since a site that's down can't say so. Two sites can watch each other.

**What MechFrame already does,** and this doesn't do again: `link-check` and `seo` read a site from the inside, once a day, for links and for what a page lacks. Railway's health check restarts a site that doesn't answer. `status-page` (wave 4) is what the public will see.

## 2. What it looks at

| | How often | What's wrong, as it's said |
| --- | --- | --- |
| **Pages:** the home page and up to 19 more | 5 minutes | It doesn't answer · nobody has that name · its certificate isn't good · it took too long (20 seconds) · it breaks (5xx) · there's no page there (404, 410) · it goes round in circles · it comes up blank · it turned the check away · it goes to another site |
| **Each page's own scripts and styles** | When they change, and each hour | The page opens, but a part of it doesn't load |
| **Forms and the checkout,** on a MechFrame site (§3) | 1 hour | It doesn't work |
| **The certificate** | With each look at the home page | It runs out in so many days |
| **The domain** | 1 day | It runs out in so many days |

**The rule behind it:** a watcher that cries wolf gets muted.

- **Twice, a minute apart,** before a page, its files or a form is called broken, and twice before it's called mended, however often Look now is pressed. What runs out is a date, so one look says it.
- **When a site doesn't answer at all,** two others that always do are asked first (`example.com` and `www.iana.org`). If neither answers, it's this site's own connection: nothing is called broken, and the page says so.
- **While a site's home page doesn't open,** nothing else of it is looked at: it would all say the same.
- **A page that turns checkers away** (401, 403, 429), or an address that goes to another site, is "couldn't tell" until it has worked once. From then on it's a break.
- **A certificate is said** in the last fifth of its life, 14 days at most, since whoever renews it does so earlier. Again at 3 days.
- **A domain is said** at 21 days, and again at 5. Registrars that renew by themselves often do it on the last day, and the words say so.

## 3. Trying a form with nothing kept: hook 18, in the kernel

An addition, SPEC 1.32, decision 0165, `0.1.0-dev.37`.

A module's `rehearsals.py`'s `REHEARSALS` is a tuple of `rehearsal.Rehearsal(key, label, run)`: what a visitor does there, done by the same code as the real one. The kernel runs it in a transaction it always rolls back, so nothing is kept, nobody is told and no email goes: a job or an email is a row, and the row is never there.

| Route | |
| --- | --- |
| `GET /api/kernel/rehearsals` | Each one of the modules that are on: its key and its label. Public |
| `POST /api/kernel/rehearsals/{key}` | Tries it: `{key, label, worked, at}`, `worked` null when there's nothing to try just now (the shop is closed, nothing is in stock). Public, 30 in ten minutes from one address |

- **Public, and safe to be:** it does less than the form it tries, which anyone may send for real. It says worked or not, never why: that's in the site's own log.
- **One at a time,** 20 seconds at most. What worked twice running stands for half an hour, so asking often costs the site nothing. What didn't stands for half a minute, and so does the first that works, after that or since the site started, so that making sure tries it again. Whoever waits 8 seconds for another to end is told to ask again: 429 `kernel.rehearsal_busy`.
- **Three modules fill it:** contact's message, campaigns' sign-up, and shop's checkout. The checkout is started at Stripe for one thing in stock, at 5.00 or more where there is one since Stripe refuses a few cents, and ended there at once, so nobody can pay it, and no order number is used up.

Also in the kernel: **`outside.certificate(answer)`**, how long the certificate of the site that answered is good for, and **`outside.certificate_fault(error)`**, whether one stopped a connection, which `link-check` had worked out for itself (0.1.2 uses the kernel's).

## 4. Interfaces

**Admin page** `/admin/watch`, "Site watch": each site with how it stands, what's wrong in words, and when it was last looked at. **Watch a site** takes an address. The first look picks the home page and up to five more from its sitemap.

**A site opened,** `/admin/watch/:id`: everything that's looked at with how it stands and how long it took; **Look now**; how much of the last 30 days its home page was up; what broke in the last 90 days, each with when and how long; and **Change**: its name, the pages to open, on or off, and take it off the list.

| Route, under `/api/site-watch/admin` | |
| --- | --- |
| `GET /sites`, `POST /sites` `{address}` | All of them, 50 at most; one added |
| `GET /sites/{id}`, `PUT /sites/{id}` `{name, paths, on, version}`, `DELETE /sites/{id}` | One opened; changed; gone with its history |
| `POST /sites/{id}/look` (202) | Looked at now, by the jobs worker |

One permission, `site-watch.site.manage`, admin's to start with. Refusals: 404 `site-watch.site_not_found`, 422 `site-watch.invalid`, and 409 `site-watch.already_watched`, `site-watch.full`, `site-watch.changed` and, for a look at one that's switched off, `site-watch.off`.

**Notices** to those who hold it, in the site and by email, each to be turned off by whoever gets it: `site-watch.broke` and `site-watch.mended`. What breaks in one look is one email. One site sends six emails a day at most; the sixth says it's the last until tomorrow, and what breaks or works again after it is said then, if it's still so.

**Dashboard:** a danger while something's broken, and a setup step, Watch a site.

## 5. Manners

- It asks as `MechFrame site watch`, sends no cookie, and reads 2 MB of a page at most.
- Every address is asked through `kernel.outside`, so a typed one can't reach the host's own network.
- When a domain runs out is read from its registry by RDAP, found through IANA's list. Some countries' registries don't say; then the page says that, and nothing is called wrong. A host's own name (`something.up.railway.app`) isn't asked about: it's the host's to renew.

## 6. Data

`site_watch_site`, one row a site; `site_watch_check`, one for each thing looked at; `site_watch_trouble`, one each time something broke, kept 90 days. Nothing about a person: no `privacy.py`.

## 7. Limits

- **A form that works isn't an email that arrives:** a rehearsal sends none. `mail-log`, on the site itself, has what became of each.
- **No browser runs,** so a page whose script fails once it has loaded looks fine from here. `error-desk`, on the site itself, sees that.
- A page for members only isn't looked at.
- It says so when it watches its own address: it can't tell you that it's down itself.
- Forms and checkouts only on a MechFrame site with this kernel or later. On any other, pages, certificate and domain.
- If the watcher is down, nobody watches.

## 8. The choices made here, easy to change later

1. **Email at once, one for each look,** and one when it's mended. It's the one module in Care that emails for each fault, since this is the kind that costs a sale each minute.
2. **Admin only,** not editors.
3. **The checkout is really started at Stripe,** then ended: most of what stops a checkout is there (a key taken back, tax not set up). Stripe charges nothing for it and it isn't a payment.
4. **Forms each hour,** pages each five minutes.
5. **Every site answers whether its forms work** to whoever asks. A key would have to be copied from site to site, and a visitor can find out the same by using the form.

## 9. Verify

- Kernel: nothing is left by one that commits, queues an email, emits an event or raises; what's remembered and for how long; a module that's off; one that hangs; the start refusing a key that isn't the module's.
- contact, campaigns, shop: each tried with nothing kept, the real thing unchanged by it; the checkout ended at Stripe, no order number used, no stock held; closed and sold out say there's nothing to try.
- Module: each row of §2's table; once isn't broken; mended after two; no network here isn't their fault; one email for one look, six a day; a certificate and a domain at each of their days; a registry that doesn't say.
- Playwright: both themes at 1440 and 390, axe, a site added, seen to break and mend, changed and taken off, by keyboard.
