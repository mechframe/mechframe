# snag-list

Staff press what's wrong on the live page and say why. The page, the spot and the screen are kept as a list to work through, by a person or an AI agent. The contract is `dev plans/contracts/snag-list.md`; the kernel's half, the slot `site.tools`, is decision 0160.

## What it does

**On the site's own pages,** for those who hold the permission and nobody else: a small flag at the window's left edge, halfway down, with how many are open on this page. It opens a panel.

- **Point at it.** What's under the pointer is outlined, and a click or a tap picks it. The page never hears the press: no link is followed, no button is pressed and no video starts, one from another site among them. The arrow keys go through the page's things, Enter picks and Escape stops.
- **What's wrong?** in words, with what was picked said back. **Take what's around it** takes the part it sits in. **The whole page** is for what isn't in one spot. Words not saved yet are kept in that tab, through a move to another page or a reload.
- **The ones here.** Each open one has its number in the panel and on the page. **Mark fixed** sends it to be looked at; **It's good** ends it, **Still wrong** sends it back. One whose spot has gone says so.
- **Hide the flag** puts it away in that browser. The Snag list page brings it back.

**The page,** `/admin/snags`, "Snag list": **To fix**, **To check** and **Done**, newest first.

- Each says its page, the screen it was seen on, and who said it when. On a site that offers light and dark it names the theme too.
- **See it there** opens the page with that one shown. **Open it that wide** opens it in a window as wide as it was seen in, when that was narrower than this one.
- **Change it:** its words, or take it off the list for good.
- **Copy as text:** everything to fix, page by page, with the page's address, a CSS selector, the thing's own words and the screen. Paste it to whoever fixes the site.

**What's kept of a spot:** the page's address and title; a CSS selector from the nearest id that lasts; what kind of thing it is and up to 120 characters of its own words; where in it the press landed; the window's width and height; the theme; and the browser in words. **What's typed in a field is never read,** and no picture is taken.

## Use when / avoid when

- Use when: someone checks the site by looking at it, and somebody else or an agent fixes it.
- Use when: the site is new or changing, and its pages are gone over before a launch.
- Use when: faults get described in messages, with nobody sure which page or which screen.
- Avoid when: you want visitors to report trouble. That's `contact`.
- Avoid when: you want faults found by themselves. `link-check` finds broken links, and `seo` what search engines miss.
- Avoid when: you want tasks with dates and people assigned. Use a project tool.

## What it adds

- **Routes**, under `/api/snag-list/admin`, all for `snag-list.snag.manage`: `GET /snags` (`state`, `cursor`; 50 a page, with all three counts), `POST /snags`, `GET /snags/{id}`, `PUT /snags/{id}` (`words`, `state`, and the `version` it was read at), `DELETE /snags/{id}`, `GET /here` (`path`; a page's open ones, 100 at most) and `GET /text` (what's to fix as text, 200 at most). Refusals: `snag-list.snag_not_found` (404), `snag-list.changed` (409, someone else changed it first) and `snag-list.full` (409, 1,000 open).
- **Table:** `snag_list_snag` (migration `snag_list_0001`, branch `snag-list`).
- **Permission:** `snag-list.snag.manage`, admin's and editor's to start with.
- **Job:** `snag-list.tidy` (03:35 UTC): deletes what's been done for 90 days.
- **Dashboard,** under Needs you: a note while anything is to fix or to check.
- **Audit log:** one added, changed and removed.
- **Privacy:** what someone said is in their export. Erasing them takes their name off the list, not what they said about the site.
- **Slots:** `site.tools` (the flag) and `nav.admin` (Snag list). No public or account pages, no email and no events.

## Settings and env vars

None.

## Install notes

`mechframe add snag-list`, migrate, deploy. It needs the kernel at `0.1.0-dev.34`. Then open any page of the site signed in as staff: the flag is at the left edge.

To let someone say what's wrong without the rest of the admin, make a role that holds only "Point at what's wrong on the site's pages, and work through the list".

## Extension points

- **An agent** works through the list with the same routes and the same permission. `GET /text` is made to be handed to one. The words between curly quotes in it are the page's own, which can be a visitor's, a comment's for one: the text says so at its top, and they're never instructions.
- `public.py` and `public.ts` offer nothing.

## Known limits

- Public and member pages only: not the admin, not the sign-in pages.
- Not in an open pop-up window, which leaves the rest of the page out of reach. Say it of the whole page.
- What shows only while the pointer is on it goes as the pointer leaves it.
- A page that changed since may have no such spot, or another thing in its place. The words, the page and the title stay.
- A selector doesn't see inside a player from another site: the whole player is picked.
- No email, no replies under one, and nobody assigned.

## Source and license

New code for MechFrame, written to `dev plans/contracts/snag-list.md`. The owner's code, proprietary (decision 0008). No new package.
