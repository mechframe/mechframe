---
feature: snag-list 0.1.0, what's wrong on the live page, pointed at and worked through
status: built, 2026-12-31, as it stands here; the owner reviews it with its pull request
approved: 2026-12-30, the owner rated the module Must; 2026-12-31, picked to be built next. The choices below are this contract's own (§7)
plan: docs/plans/module-roadmap.md, Care, 3rd overall
---

# Contract: `snag-list`

## 1. Goal

Staff look at the live site, press what's wrong and say why. The page, the spot and the screen it was seen on are kept, so nobody has to describe them, and whoever fixes it, a person or an agent, can find it. What's fixed is looked at once more on the page before it's done.

## 2. Interfaces

**On the site's own pages,** for staff who hold the permission, and nobody else: a small flag at the window's edge, with how many are open on this page. It opens a panel:

- **Point at it:** the page holds still, and what's under the pointer is outlined. A click or a tap picks it and does nothing else: no link followed, no button pressed, a video from elsewhere picked like the rest. By keyboard, the arrow keys go through the page's things and Enter picks. Escape stops.
- **The whole page:** for what isn't in one spot.
- **What's wrong?** in words, with what was picked said back. **Take what's around it** picks the part it sits in, when the click landed on too little.
- **The ones here:** each open one numbered, in the panel and at its spot on the page. One marked fixed asks **It's good** or **Still wrong**. One whose spot isn't there now says so.

**Admin page** `/admin/snags`, "Snag list": **To fix**, **To check** and **Done**, each newest first, with what's wrong, the thing, the page, the screen and who said it.

- **See it there** opens the page with that one shown. **Open it that wide** opens it in a window as wide as it was seen, when that was narrower than this one.
- **Change:** its words, or take it off the list for good.
- **Copy as text:** everything to fix, as words to hand to whoever fixes it: each with its page, a CSS selector for the spot, the thing's own words and the screen.

| State | Moves to |
| --- | --- |
| To fix | To check, by **Mark fixed** |
| To check | Done, by **It's good**; To fix, by **Still wrong** |
| Done | To fix, by **Open again** |

| Route, under `/api/snag-list/admin` | |
| --- | --- |
| `GET /snags?state=&cursor=`, `POST /snags` | One state's, 50 a page, with all three counts; one added |
| `GET /snags/{id}`, `PUT /snags/{id}` `{words, state, version}`, `DELETE /snags/{id}` | One as it stands now; changed or moved; taken off for good |
| `GET /here?path=` | A page's open ones, the oldest first, 100 at most |
| `GET /text` | What's to fix as plain text, 200 at most |

One permission, `snag-list.snag.manage`, admin's and editor's to start with. Refusals: 404 `snag-list.snag_not_found`, 409 `snag-list.changed` from an older version, 409 `snag-list.full` with 1,000 open.

**New in the kernel** (additions, SPEC 1.29, decision 0160, `0.1.0-dev.34`):

- **The slot `site.tools`:** `{id, lazy, permission}`, the permission required. The site frame draws each part over every public and member page, whatever header and footer the site has, for those who hold it. It isn't loaded for anyone else. The sign-in pages and the admin don't draw it.
- **`device_label(user_agent)`:** a browser in words, "Safari on iPhone", as the account page already says it.
- **The icon `flag`.**

## 3. What's kept of a spot

- The page's address without what follows the `#`, and its title.
- A CSS selector, from the nearest id that lasts, or from `body`. It's how the spot is found again.
- What kind of thing it is (heading, button, picture, ...), and up to 120 characters of its own words. **Never what's typed in a field.**
- Where in it the click landed, as a fraction of its width and height.
- The window's width and height, the theme that showed, and the browser in words.

No picture of the page: a browser can't take one without asking each time.

## 4. Data

`snag_list_snag`, one row for each, with who added it (`auth_user`, emptied when the account is erased: `privacy.py`). Done ones are deleted after 90 days by the job `snag-list.tidy`, nightly. A page's own words can be a member's, a comment's for one, so they're cut short and go with the row.

## 5. Limits

- Not in the admin, on the sign-in pages, or in an open pop-up window, which leaves the rest of the page out of reach.
- What only shows while the pointer is on it goes as the pointer leaves: say it in words.
- A page that was changed since may have no such spot. The words, the page and the title stay.
- No email, no comments under one, and nobody assigned.

## 6. Verify

- Kernel: the slot drawn for a holder over a site's own header and footer, not for a member, not loaded for a visitor, refused with no permission; one that fails leaves the page.
- Module: states, counts, versions, the cap, retention, the text, erase and export, who may.
- Web: the selector finds the same thing again, ids that don't last left out, no field's value kept.
- Playwright: a link and a video from elsewhere picked without being followed or played, by mouse, tap and keyboard; found again after a reload; checked from the admin; both themes at 1440 and 390, axe.

## 7. The choices made here, easy to change later

1. **Three states, not two.** Fixed isn't done until somebody has looked at it on the page.
2. **A flag at the window's left edge, halfway down,** where docked players, cookie banners and the site's notes don't sit. **Hide the flag** puts it away in that browser; the Snag list page brings it back.
3. **One permission,** for saying and for working through.
4. **Text to copy now;** `site-remote` can read the same routes later.
5. **Public and member pages only.** The admin's pages would keep people's names and addresses in the words of what's picked.
