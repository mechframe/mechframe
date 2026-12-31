---
feature: redirects 0.1.0, old addresses that still land, and an old domain that forwards
status: built, 2026-12-31, as it stands here; the owner reviews it with its pull request
approved: 2026-11-13, the owner rated the module Must; 2026-12-30, asked for the launch's modules to be built while away. The choices below are this contract's own (§7)
plan: docs/plans/module-roadmap.md, wave 1, ahead of `migrate`
---

# Contract: `redirects`

## 1. Goal

A site that replaces an older one keeps the older one's links working: the ones in Google, in people's bookmarks and on other sites. An owner writes where each old address went, or pastes the whole list, and sees which old addresses people still ask for that lead nowhere.

**What MechFrame already does,** and this doesn't do again: a blog post whose address changes sends its old one on, and `www.` goes to the site's own address.

## 2. Interfaces

**Admin page** `/admin/redirects`, "Old addresses":

- **Add one:** the old address, where it goes, and "Everything under it too", with "Keep the rest of the address" for a section that moved whole (`/journal/spring` to `/blog/spring`). An old address may be pasted whole, `https://old.example/about-us/?x=1`: the site keeps `/about-us`.
- **Add a list:** one a line, the old and the new with a comma, a tab, a semicolon or a space between, as a spreadsheet copies. It's read first and shown back, each line that can't be used with why, and nothing is saved until **Add them**.
- **The list,** newest first, searched: old, new, how often it was used and when last, and what's wrong if anything is.
- **Asked for, and not here:** the addresses people and search engines asked for that have no page, the most asked first, each with **Send it on** (fills the form) and **Leave it**.

| It says | When |
| --- | --- |
| Not used | The site answers that old address itself: a page always wins |
| Goes nowhere | There's no page where it goes |

| Route, under `/api/redirects/admin` | |
| --- | --- |
| `GET /redirects?q=&cursor=`, `POST /redirects` | The list; one added |
| `PUT /redirects/{id}` `{…, version}`, `DELETE /redirects/{id}` | Changed; taken away |
| `POST /list` `{text, save}` | A pasted list read, and saved when `save` |
| `GET /missed`, `POST /missed/leave` `{path}` | What was asked for and isn't here; one left |

One permission, `redirects.redirect.manage`, admin's and editor's to start with. Refusals: 422 `redirects.not_usable` on `old` or `to`, 422 `redirects.list_too_long`, 404 `redirects.redirect_not_found`, 409 `redirects.changed` from an older version, and 409 `redirects.needed` when another would go round in a circle without the one taken away.

**New in the kernel** (additions, SPEC 1.28, decision 0154, `0.1.0-dev.33`):

- **Hook 17, `server_copy.py`'s `MOVED`,** a `server_copy.Finder`: `async def find(db, path, by) -> Moved | None`, asked only once nothing on the site answers `path`. `by` is `person` or `search` for a visit, by what the browser or the crawler says of itself, and None when a module only reads the site: then nothing may be written down. So `seo` and `link-check` follow old addresses too.
- **`Moved(..., away=True)`:** a move to an `https` address elsewhere. The visitor's query never goes with it.
- **A move a finder gave is kept an hour** by browsers, not for good, so a mistake can be put right.
- **In the app,** a link to an address it has no page for asks the site once, and follows if it moved.
- **`OLD_SITE_HOSTS`:** other names this site used to have. Any address there goes to the same one at `SITE_URL`, as `www.` does, but for the webhooks, which nobody forwards.

## 3. How an address is found

1. A page, a file or the kernel's own address always wins. A redirect can't hide one.
2. The address without its query, its last slash and its capitals. An exact one wins; else the longest one marked "everything under it".
3. 301. The visitor's query goes along within the site.
4. An old address with a last slash (`/about-us/`) takes two moves: the kernel drops the slash first, as it always has.

**Refused as it's saved:** the home page and the site's own `/api` and `/admin`; one that leads back to itself, through others too; an `http` address elsewhere; one with `/./` or `/../` in it, which a browser takes out; one that's here already.

## 4. Data

- `redirects_redirect`: the old address, as typed and as it's matched, where it goes, the two switches, how often used and when last, a version.
- `redirects_missed`: an address asked for, how often by people and by search engines, first and last. **Never who asked,** nor the query. It keeps 2,000 at most; a job each night lets go of what nobody asked for in 90 days and all but the 1,000 most asked.

A request counts as a person's when the browser says it's opening a page (`Sec-Fetch-Dest: document`), and as a search engine's by its name. Scanners looking for a way in say neither, so they aren't written down. Nor is an address with an `@`, which may name somebody, one with a step that starts with a dot, or WordPress's sign-in pages.

Nothing about a person: no `privacy.py`.

## 5. Limits

- An address told apart by its query alone (`/?p=123`) can't be sent on: `/` is the home page.
- 10,000 redirects, and 1,000 lines in one list.
- No patterns beyond "everything under it".
- A page a module draws that finds its own thing gone (a blog post) shows that in the app; asked of the site, it's sent on.

## 6. Verify

- Kernel: asked only when nothing answers; off with its module; `by` for a browser, two crawlers, a script and a reader; a move away without the query; an old host, its `www.`, a webhook there, and a made-up host.
- Module: exact before longest; capitals, slashes, encoded letters; the rest kept, never onto another host (`//evil.example`); loops through three; a list with every kind of bad line; counted by whom; the cap; permissions; a save someone else got to first.
- Playwright: an old address opened and landed; one asked for, seen in the list, sent on and landed; a list pasted; the page in both themes at 1440 and 390, axe.

## 7. The choices made here, easy to change later

1. **A page always wins,** so nobody can hide one by mistake.
2. **Always "for good" to a search engine (301), an hour to a browser.** No choice between kinds to get wrong.
3. **What isn't here is counted,** by address alone, so the list after a move writes itself.
4. **No email.** The dashboard says when an address was asked for five times in a week.
5. **Editors may do it,** as they may rename a page.
