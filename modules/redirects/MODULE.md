# redirects

Sends old addresses to where their pages are now, and lists the ones people ask for that lead nowhere. For a site that replaces an older one, whose links are still in Google, in bookmarks and on other sites. The contract is `dev plans/contracts/redirects.md`; the kernel's half, hook 17 and `OLD_SITE_HOSTS`, is decision 0154.

## What it does

**A visit.** Once nothing on the site answers an address, the kernel asks here before it says 404. An address on the list is sent on for good (301), kept an hour by browsers, so a mistake can be put right. The visitor's query goes along within the site, never to another one.

**How an address is matched:** without its query, its last slash, its doubled slashes and its capitals. One written down exactly wins; else the longest one marked "Everything under it too". With "Keep the rest of the address", `/journal/spring` goes to `/blog/spring` when `/journal` goes to `/blog`.

**A page always wins.** The site's own pages, its files, `/api` and `/admin` are answered first, so nothing on this list can hide one. The list says "Not used" of an old address the site has a page at.

**The page,** `/admin/redirects`, "Old addresses":

- **Asked for, and not here:** the addresses people and search engines came to and found nothing at, the most asked first. **Send it on** fills the form; **Leave it** takes one off: it's counted still, and not said, until it's forgotten as any of them is (90 days unasked for, or past the 1,000 most asked).
- **Sent on:** each old address, where it goes, how often it was used and when last, and what's wrong: "Not used", or "Goes nowhere" when there's no page where it goes.
- **Add one:** the old address may be pasted whole, from any site; its path is kept.
- **Add a list:** one a line, the old and the new with a comma, a tab, a semicolon or a space between, as a spreadsheet copies. It's read first and shown back, each line that can't be used with why. Nothing is saved until **Add them**.

**It refuses, as it's saved:** the home page, `/api` and `/admin`; an address told apart by its query alone (`/?p=123`); one that's on the list already; an `http` address on another site; one written with `/./` or `/../` in it, which a browser takes out before it asks; and any that would go round in a circle, through others too. Taking one away is refused the same way when another would go round without it.

**What it counts, and what it doesn't.** An address that leads nowhere is counted when a browser says that it's opening a page, or when a search engine asks. Everything else, scanners looking for a way in among it, isn't written down, nor is an address with an `@` or a step that starts with a dot. **Who asked is never kept.**

## Use when / avoid when

- Use when: the site replaces an older one.
- Use when: pages were renamed or a whole section moved.
- Use when: the site changed its domain name (with `OLD_SITE_HOSTS`, below).
- Avoid when: the site is new and never had another address.
- Avoid when: you want the links on your own pages checked. That's `link-check`, which follows the old addresses kept here.
- Avoid when: you want short links counted for a campaign.

## What it adds

- **Routes**, under `/api/redirects/admin`, all for `redirects.redirect.manage`: `GET /redirects` (`q`, `cursor`; 50 a page), `POST /redirects`, `PUT /redirects/{id}` (with its `version`), `DELETE /redirects/{id}`, `POST /list` (`text`, `save`), `GET /missed` and `POST /missed/leave`. Refusals: `redirects.not_usable` (422, on `old` or `to`), `redirects.list_too_long` (422), `redirects.redirect_not_found` (404), `redirects.changed` (409, someone else saved first) and `redirects.needed` (409, another would go round without it).
- **Tables:** `redirects_redirect` and `redirects_missed` (migration `redirects_0001`, branch `redirects`). Neither says anything about a person.
- **Permission:** `redirects.redirect.manage`, admin's and editor's to start with.
- **Job:** `redirects.tidy` (03:25 UTC): lets go of what nobody asked for in 90 days, and of all but the 1,000 most asked.
- **Dashboard,** under Needs you: a warning when an address that leads nowhere was asked for five times or more in a week.
- **Audit log:** one added, changed or removed, and a list added with its count.
- **Hook 17:** `server_copy.py`'s `MOVED`.
- **Admin page:** `/admin/redirects`, Old addresses in the sidebar (slot `nav.admin`). No public or account pages, no email and no events.

## Settings and env vars

None of its own. **`OLD_SITE_HOSTS`** is the kernel's, for a site that changed its name: the names it used to have, with a comma between them (`old.example, older.example`). Any address there, with or without `www.`, goes to the same one at `SITE_URL`, and then through this list. The host also has to be told to answer for those names.

## Install notes

`mechframe add redirects`, migrate, deploy. It needs the kernel at `0.1.0-dev.33`.

**Moving a site over:**

1. List every address the old one has: its sitemap, and what Google Search Console says is linked to.
2. Put where each goes beside it in a spreadsheet, and paste the two columns into **Add a list**.
3. Put the old site's name in `OLD_SITE_HOSTS` if the name changes, and keep that name paid for.
4. After the switch, look at **Asked for, and not here** each day for a week or two.

## Extension points

- A module whose own things change address answers the old one from its page, with a `server_copy.Moved`, as `blog` does for a post. It needs nothing here.
- `public.py` and `public.ts` offer nothing: the list is staff's to see.

## Known limits

- An address told apart by its query alone can't be sent on: `/?p=123` is the home page.
- 10,000 old addresses, 1,000 lines in one pasted list, and 2,000 addresses counted at once.
- No patterns beyond "Everything under it too".
- An old address with a last slash takes two moves: the kernel drops the slash, then this sends it on.
- A page a module draws that finds its own thing gone (a blog post) says so in the app; opened afresh, its address is sent on.

## Source and license

New code for MechFrame, written to `dev plans/contracts/redirects.md`. The owner's code, proprietary (decision 0008). No new package.
