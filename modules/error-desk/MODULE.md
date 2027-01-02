# error-desk

The errors visitors' browsers hit, as a list to work through: on which page, in which browser, how often, and the line of code. Nothing in it says who. The contract is `dev plans/contracts/error-desk.md`; the kernel's half, hearing of one, is decision 0166.

## What it does

**When something on a page breaks for a visitor, the site's people see it.** Nobody else tells them: the visitor leaves, and the server answered well, so its own log is clean.

**One row an error, however often it happens.** Two are the same when they have the same name and come from the same line of the same file. The line is known by its words, not its number, so an edit above it changes nothing, and Chrome's words and Safari's for one fault are one row.

| Each says | |
| --- | --- |
| What visitors saw | The whole page failed, a part of it was missing, or maybe nothing, such as a button that did nothing |
| The error | Its name and its words |
| Where it happened | The page and the browser it happened on most, and how many others there are. Opened, the 20 of each it happened on most, with how often. 100 of each are counted |
| How often | Times, not people, with the first and the last |
| Where it is in the code | The file, the line and the line's own words, whose code it is (a module's, MechFrame's or the site's own pages) and what led there |

**Open, fixed or ignored.**

- **Fixed:** it goes from the list. Seen again in the build it was last seen in, that's a tab somebody had open from before the fix, and it stays fixed. Seen in a newer build, it opens again and says it came back.
- **Ignored:** it's still counted, and the Dashboard leaves it out.

**As text:** one, or all the open ones, 50 at most, to paste to whoever fixes the site, a person or an AI agent. What a browser sent is in curly quotes there, and the text says that anybody can send one.

**What isn't here,** because it isn't the site's fault: a browser extension's errors, a tab from before an update, a connection that dropped, crawlers. And what could say who is taken out before this module sees it: an email address, a token, anything in quotes that isn't a name in code, and the address of any page that search engines may not list (`/account/orders/:id` in its place).

## Use when / avoid when

- Use when: a site has its own pages or takes money, and you'd rather hear that a page breaks than lose the visitor.
- Use when: an agent looks after the site. The text says where to look.
- Avoid when: you want to hear that the site is down, or its checkout is. That's `site-watch`, on another site.
- Avoid when: you want the server's own errors. Set `SENTRY_DSN`, which the kernel reads.
- Avoid when: you make apps and want their crashes. That's `crash-reports`, when it's built.

## What it adds

- **Routes**, under `/api/error-desk/admin`, all for `error-desk.error.manage`: `GET /errors` (`state`, `cursor`), `GET` and `PUT /errors/{id}`, and `GET /text`. Refusals: `error-desk.error_not_found` (404). What browsers send comes in through the kernel's `POST /api/kernel/page-errors`.
- **Tables:** `error_desk_error` (migration `error_desk_0001`, branch `error-desk`). Nothing in it is about a person, so there's no `privacy.py`.
- **The permission:** `error-desk.error.manage`, admin's to start with.
- **Jobs:** `error-desk.tidy`, each night: an error not seen for 90 days goes.
- **Hooks it fills:** errors in visitors' browsers (hook 20, `page_errors.py`'s `HEAR`); dashboard: `error-desk.open`, a danger when one seen in the last week took a whole page, a warning otherwise.
- **Audit log:** one marked fixed, ignored or open again.
- **Admin pages:** `/admin/errors`, Page errors in the sidebar (slot `nav.admin`). No public or account pages.

## Settings and env vars

None of its own.

## Install notes

`mechframe add error-desk`, migrate, deploy. It needs the kernel at `0.1.0-dev.38`.

- **A site made before that kernel** adds one line to its own `web/vite.config.ts`, in `build`: `sourcemap: "hidden"`. An upgrade doesn't touch that file. Without the line the list names built files (`assets/index-CsO2uJtx.js`), and each error's page says so.
- **The source maps** are in the built folder on the server, a few megabytes, and are never sent to anybody: an address that ends in `.map` is a 404.
- **To see it work,** nothing needs doing: what breaks is there. An error typed into a browser's own console isn't the site's, and isn't listed.

## Extension points

- **Something else that hears:** any module's own `page_errors.py` (hook 20), to send each to another tool, say. Each hears by itself, and one that fails keeps nobody else from hearing.
- **A part of a page that says its name when it breaks:** put it in the kit's `ErrorBoundary`, with its `where`.
- **Which two are the same:** `mark` in `backend/error_desk/service.py`.

## Known limits

- **A browser too old to read the site's code at all** says nothing: none of the site's code ran.
- What the site's code caught and dealt with isn't an error, such as a form that says it didn't send.
- It counts times, not people: five visits by one person are five.
- Anyone can send a made-up one, as with any public form. It can only name places that are in the build. At 500 errors, the one seen longest ago makes room, an ignored one last.
- Without source maps, one fault can be two rows after an update, when its words change with the build.
- No email. The Dashboard says it.

## Source and license

New code for MechFrame, written to `dev plans/contracts/error-desk.md`. The owner's code, proprietary (decision 0008). No new package: source maps are read by the kernel's own `source_maps.py`.
