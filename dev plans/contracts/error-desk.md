---
feature: error-desk 0.1.0, the errors visitors' browsers hit, as a list to work through
status: built, 2027-01-01, as it stands here; the owner reviews it with its pull request
approved: 2026-12-30, the owner rated the module; 2027-01-01, picked to be built next. The choices below are this contract's own (§8)
plan: docs/plans/module-roadmap.md, Care, 3rd
---

# Contract: `error-desk`

## 1. Goal

When something on a page breaks in a visitor's browser, the site's people see it: on which page, in which browser, how often, and where in the code, with the line itself. Nothing says who hit it. Nobody else tells them: a visitor leaves, and the site's own log never hears of it.

**What MechFrame already does,** and this doesn't do again: `site-watch` tries a site from outside and runs no browser. Sentry, with `SENTRY_DSN`, hears what breaks on the server. `crash-reports` (wave 4) is for a site owner's own apps.

## 2. Hearing of one: hook 20, in the kernel

An addition, SPEC 1.33, decision 0166, `0.1.0-dev.38`.

**In the browser,** from the moment the kernel's code runs: what no code caught, a promise nobody handled, a part that failed to draw (`ErrorBoundary`) and a page that did (`RouteError`). Each goes to `POST /api/kernel/page-errors` once, five in one page load at most, without the visitor's cookies. Nothing is fetched or sent while nothing breaks.

**On the server** the kernel leaves out what isn't the site's fault, takes out what could say who, and finds the place in the code. Then it hands a `PageError` to each module that is on and listens: its `page_errors.py`'s `HEAR`, `async def (db, error)`. So no module ever holds what the browser sent.

| Left out | How it's known |
| --- | --- |
| A browser extension's errors, and what an app's own browser adds to a page | The first place in the error isn't a file of this site's build |
| A tab still open from before an update | The build it names isn't the one served now |
| A connection that dropped, a page left while it loaded, a page's code that didn't arrive | Its words or its name |
| Crawlers | The browser's own name for itself |
| A browser's harmless warnings (`ResizeObserver loop`), and `Script error.`, which says nothing | Its words |

| What a `PageError` says | |
| --- | --- |
| `saw` | `page`, the whole page failed; `part`, a part of it was missing (`part` says which); `nothing`, neither |
| `name`, `message` | `TypeError`, and its words on one line, 300 characters. An email address, a token, an address's query go (`kernel.redact`), and so does anything in quotes that isn't a name in code. Of JSON that couldn't be read, everything in quotes goes but a single character: a name there may be a person's |
| `page` | A public page that search engines may list, as it is: `/blog/hello`. Any other, the shape of its address: `/account/orders/:id`, since a real one could lead to a person |
| `device` | `Safari 17 on iPhone`. Nothing else of the browser is kept |
| `place`, `code`, `frames` | The file, line and column in the site's own source, that line's own words, and what led there, ten at most |
| `build` | The build it happened in |

**The place in the code** comes from the build's source maps, which a new site now makes (`sourcemap: "hidden"` in `web/vite.config.ts`). They're read on the server alone: the address of one is a 404, however it's written. An existing site adds the line itself. Without it, places are the built files' own and the line's words are missing.

- **Public,** since visitors aren't signed in, 20 in ten minutes from one address, always 204, whatever came of it.
- A report is at most 12 KB. One that isn't in the right shape is a 422.

## 3. What the module keeps

One row an error, however often it happens. Two are the same when they have the same name and come from the same line of the same file. The line is known by its words, not its number, so an edit above it changes nothing, and Chrome's words and Safari's for one fault meet. An error the code made itself (`new Error("…")`) counts its words too, since one line often throws many. Without a source map, it's the name, the words with the numbers out, and the file.

| | |
| --- | --- |
| **Open** | To be fixed |
| **Fixed** | Somebody said so. Seen again in the build it was last seen in, that's a tab from before the fix and it stays fixed. Seen in another build, it opens again and says it came back |
| **Ignored** | Still counted, never said |

- 500 at most. Past that, the one seen longest ago makes room, an ignored one last. Two new ones at the same moment can leave one too many until the night.
- Gone 90 days after it was last seen.
- The 20 pages and 20 browsers it happened on most, each with how often, and how many others there are. 100 of each are kept and counted. Past that, a new one takes the place of the rarest, whose count starts over if it comes back.

## 4. Interfaces

**Admin page** `/admin/errors`, "Page errors", under the Dashboard. Open, Fixed and Ignored, the last seen first. Each row: what visitors saw, in words; the error; its page; its browser; how often, and when last. **Open it** shows all of it: the line of code, what led there, each page and browser, and the build. **Copy as text** there, and for the whole open list, is for handing to whoever fixes it, a person or an agent.

| Route, under `/api/error-desk/admin` | |
| --- | --- |
| `GET /errors?state=&cursor=` | 50 a page, with how many there are in each state |
| `GET /errors/{id}`, `PUT /errors/{id}` `{state}` | One whole; moved |
| `GET /text` | The open ones in words, 50 at most |

One permission, `error-desk.error.manage`, admin's to start with. Refusals: 404 `error-desk.error_not_found`.

**Dashboard:** while an open one was seen in the last seven days: a danger when a whole page failed, a warning otherwise.

## 5. Data

`error_desk_error`. Nothing about a person, so no `privacy.py`: no account, no address of the visitor's, no session, no moment-by-moment trail. The visitor's address counts toward the rate limit, as on every public route, and isn't kept.

## 6. Manners

- It costs a visitor nothing until something breaks, then one small request, which never makes another error.
- It never shows the visitor anything. What they see is the kernel's own words, as before.

## 7. Limits

- **A browser too old to read the site's code at all** says nothing: no code of the site's ran.
- What the site's code caught and dealt with isn't an error, such as a form that says it didn't send.
- It counts times, not people: five visits by one person are five.
- Anyone can send a made-up one, as with any public form. It can only name places that are in the build, and 500 is the most there can be.
- An error with no source map groups less well after each update.

## 8. The choices made here, easy to change later

1. **No email.** The Dashboard says it. `site-watch` emails for what stops a sale.
2. **Admin only,** not editors: it's code.
3. **Staff's own browsers count too,** on the admin's pages as well: an admin page that breaks is worth knowing about.
4. **90 days.**
5. **The source maps are never public.** A site whose code is open anyway could serve them, and nothing here needs it.

## 9. Verify

- Kernel: each row of both tables in §2; Chrome's, Firefox's and Safari's ways of writing a stack; a map with and without its words; `.map` never served; a module that's off; one that fails while another hears; nobody listening.
- Web: each of the four ways in; once each, five a load; nothing sent in development; a send that fails says nothing.
- Module: the same fault from two browsers and two builds; fixed, then seen in the old build and a new one; ignored; 501; 90 days.
- Playwright: a page that really breaks in the built app, at its line in the source; the admin page in both themes at 1440 and 390, axe, by keyboard.
