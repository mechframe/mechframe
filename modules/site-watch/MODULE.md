# site-watch

Uses a site as a visitor would, and tells its owner when something on it breaks: its pages, its forms and checkout, its certificate and its domain. It runs on another site than the one it watches. The contract is `dev plans/contracts/site-watch.md`; the kernel's half, a form tried for real with nothing kept, is decision 0165.

## What it does

**Every five minutes it opens each site's pages,** the home page and up to 19 more, as a visitor who has never been there gets them. The first look picks five from the site's own sitemap, and staff change them as they like.

| It looks at | How often | It says |
| --- | --- | --- |
| A page | 5 minutes | It doesn't answer, can't be found, takes longer than 20 seconds, answers with an error, isn't there any more, goes round in circles, comes up blank, turned the check away, or goes to another site |
| A page's own scripts and styles | When they change, and each hour | The page opens, but a part of it doesn't load |
| Forms and the checkout, on a MechFrame site | 1 hour | It doesn't work |
| The certificate | With the home page | It runs out on a day, in so many days: in the last fifth of its life, 14 days at most, and again at a tenth, 3 days at most |
| The domain | 1 day | The same, at 21 days and again at 5 |

**A form is tried for real, with nothing kept.** A MechFrame site says itself whether its contact form, its newsletter's sign-up and its checkout work (the kernel's `/api/kernel/rehearsals`, hook 18): each is run as for a visitor, in a transaction that's undone. A checkout is started at Stripe and ended there at once. No message, order or email comes of it.

**It's careful before it says "broken",** since a watcher that cries wolf gets muted:

- A page, its files and a form are looked at twice, a minute apart, before they're called broken, and twice before they're called mended. A certificate or a domain that runs out is a date, so one look says it.
- When a site doesn't answer at all, `example.com` and `www.iana.org` are asked first. If neither answers, it's this site's own connection: nothing is called broken, and the page says so.
- While a home page doesn't open, nothing else of that site is looked at, so one fault is one email.
- What can't be told from outside (a page that asks for a sign-in, a firewall, an address that goes to another site) is "Couldn't tell" until it has worked once. From then on it's a break.

**It emails at once,** what broke and what puts it right, and again when it works. What breaks in one look is one email. One site sends six a day at most, and the sixth says it's the last until tomorrow. What breaks or works again after that is said then, if it's still so.

**The pages:** `/admin/watch`, every site, the ones in trouble first; and one opened: what's wrong with what to do about it, each thing that's looked at, how much of the last 30 days its home page was up, and what broke in the last 90. **Look now** looks at everything at once. **Change** has its name, its pages, and a switch for while it's being worked on.

## Use when / avoid when

- Use when: a site earns money, and its owner wants to hear that it broke before a customer says so.
- Use when: somebody looks after several sites, and wants them all on one page.
- Use when: there are two sites. Each can watch the other.
- Avoid when: there's one site and nothing else to run this on. It can't say that it's down itself.
- Avoid when: you want the links on a site's pages checked. That's `link-check`, on the site itself.
- Avoid when: you want the public to see whether a site is up. That's `status-page`, when it's built.

## What it adds

- **Routes**, under `/api/site-watch/admin`, all for `site-watch.site.manage`: `GET` and `POST /sites`, `GET`, `PUT` and `DELETE /sites/{id}`, and `POST /sites/{id}/look` (202; 20 in ten minutes for each account). Refusals: `site-watch.site_not_found` (404), `site-watch.invalid` (422), and `site-watch.already_watched`, `site-watch.full`, `site-watch.changed` and `site-watch.off` (409).
- **Tables:** `site_watch_site`, `site_watch_check` and `site_watch_trouble` (migration `site_watch_0001`, branch `site-watch`). None says anything about a person.
- **The permission:** `site-watch.site.manage`, admin's to start with.
- **Jobs:** `site-watch.round`, every five minutes, and `site-watch.look`, one site, when asked and a minute after something went otherwise.
- **Notices:** `site-watch.broke` and `site-watch.mended`, in the site and by email, to whoever holds the permission. Each person can turn either off.
- **Dashboard:** a danger while something is broken, a warning while something runs out soon, and a setup step, Watch a site.
- **Audit log:** a site added, changed and taken off.
- **Admin pages:** `/admin/watch` and `/admin/watch/:id`, Site watch in the sidebar (slot `nav.admin`). No public or account pages.

## Settings and env vars

None of its own.

## Install notes

`mechframe add site-watch`, migrate, deploy, then **Watch a site**. It needs the kernel at `0.1.0-dev.37`.

- **On the site that watches,** the process that runs the jobs has to run all the time and reach the internet on ports 80 and 443.
- **On a site that's watched,** nothing. Its forms and checkout are tried once it has the kernel at `0.1.0-dev.37` and contact 0.1.7, campaigns 0.1.13 and shop 0.1.20.
- **A firewall in front of a watched site** may take the check for a robot. Let the user agent `MechFrame site watch` in.

## Extension points

- **Another form:** any module's `rehearsals.py` (hook 18), a site's own module's too. It shows here by itself at the next look.
- **The words** for each kind of trouble and what puts it right: `backend/site_watch/words.py`, for the page and the emails alike.
- **How careful it is:** `backend/site_watch/verdict.py`.

## Known limits

- **If the watcher is down, nobody watches.** Two sites can watch each other.
- **No browser runs,** so a page whose script fails once it has loaded looks fine from here.
- **A form that works isn't an email that arrives:** none is sent. `mail-log`, on the site itself, has what became of each.
- A page for members only isn't looked at.
- On a site that isn't MechFrame's: pages, the certificate and the domain.
- Not every registry says when a domain runs out. The page says so, and nothing is called wrong.
- 50 sites at most. It reads the first 2 MB of a page, and 20 of its own scripts and styles.
- A look at a site takes four minutes at most. One that takes longer ends there and keeps what it had found.

## Source and license

New code for MechFrame, written to `dev plans/contracts/site-watch.md`. The owner's code, proprietary (decision 0008). No new package.
