---
feature: seo 0.1.0, how every page looks on Google and when it's shared, what's missing, and its share picture
status: built to; the owner reviews it with its pull request
approved: 2026-12-29, the owner rated the module Must ("SEO desk"); 2026-12-30, asked for it to be built while away. The choices below are this contract's own (§7)
plan: docs/plans/module-roadmap.md, wave 1 (`seo`, with `link-check`)
---

# Contract: `seo`

## 1. Goal

An owner opens one page and sees every public page of the site as Google shows it and as a shared link shows it, the ones with something missing first, each with what's wrong, why it matters and where to fix it. A page with no picture gets one made.

**What MechFrame already does,** and this doesn't do again (SPEC 9): each page's title, description, canonical, Open Graph and Twitter tags, JSON-LD, words without scripts, real 404s, `sitemap.xml`, `robots.txt` and `llms.txt`. Editors already have a search title and description where a module keeps them (`SearchFields`), and Settings › Site has the site's own. Nobody can see how it all came out, page by page. That's the gap.

## 2. Interfaces

**Admin page** `/admin/seo`, "SEO":

- **The top line:** "36 of 42 pages are ready. 6 need a look.", when the site was last looked at, and **Look again**.
- **The whole site:** what every page leans on. Whether search engines are asked to stay away (`ROBOTS_NOINDEX`), the site's description, its share image, its logo, whether AI crawlers may read it. Each says how it stands and links to Settings › Site. Links to the three files crawlers read.
- **Share pictures:** a switch, "Make one for every page that has none".
- **The pages,** the ones that need a look first. Filter by what's wrong; search by title or address. A row says its title, its address and what's missing.
- **A page opened** (a dialog): how it looks on Google, how it looks shared, each thing to fix with why it matters, and the buttons: Edit it (its editor in the admin, where it has one), See the page, Look again, Make a picture, or Take the picture off.

| It says | When |
| --- | --- |
| **Doesn't open** (a problem) | It's in the sitemap, and answers a 404, a move or a failure |
| No title, No description, No heading, No words, No picture | It has none, and for a picture neither has the site |
| Same title as another page, Same description as another | The same words on two pages |
| Long title, Long description | Over 70 and 160 characters, the kit's own limits (`SearchFields`) |
| Pictures with no words | An image in its words has no `alt` |
| Hidden | It asks search engines to leave it out, yet the sitemap lists it |
| The site's picture (a note, never a fault) | It has none of its own, so it's shared with the site's |

A length isn't a rule of Google's: it cuts a title or a description to the width it has. The page says so.

| Route, under `/api/seo/admin` | Permission |
| --- | --- |
| `GET /site`, `GET /pages?show=&q=&cursor=` | `seo.page.read` |
| `POST /look` (202), `POST /pages/look` `{path}` | `seo.page.read` |
| `PUT /pictures` `{path, colours}`, `DELETE /pictures?path=`, `PUT /pictures/rule` `{on, colours}` | `seo.picture.write` |

Admin and editor start with both.

**The share picture:** 1200 × 630 PNG: the page's title, the site's name and an accent bar, in the theme's own colours (read from the page the button is on, as blog's covers are) and the kernel's Inter, drawn by `kernel.svg`. No AI and no cost. It's kept in the public bucket, and served for a page only while the page has no picture of its own. When the page's title changes, the next look draws it again.

**New in the kernel** (additions, SPEC 1.14, decision 0149, `0.1.0-dev.19`)

- **`server_copy.listed(db)`**: every page the sitemap lists, each with whose it is.
- **`server_copy.read(db, path)`**: what the site answers a visitor at an address on it now, and nothing of who's asking: a page with its head and words as served, a file, a page behind a sign-in, a move, nothing, or a failure. The shell answers through the same code, so the two can't disagree.
- **`server_copy.py`'s `PICTURES`**, a `server_copy.Pictures`: the picture a module made for a page that has none of its own. It goes in the head in place of the site's card, and in `server_copy.preview`.
- **`create_worker(site=)`**: a jobs worker of its own knows the site's pages. Without it `listed` and `read` say so (`server_copy.NotServed`), rather than answer half the site.
- **`server_copy.hidden()`**: whether the whole site asks not to be indexed.

**Jobs:** `seo.look` when asked, a minute after content goes live or comes down, and nightly (07:40 UTC). **Dashboard:** a danger when a listed page doesn't open; a warning when pages have no title or no description.

## 3. Data

- `seo_page`: a row for each listed page as the last look found it: address, whose, title, description, picture and where it's from, counts, what's wrong. No words of the page.
- `seo_picture`: each picture made: its page, its file, the title and colours it was drawn with.
- `seo_look`: one row, how the last look went.

Nothing about a person: no `privacy.py`. A page that's gone leaves with the next look; its picture 30 days later, so a post taken down for a day keeps its own. A picture replaced or taken off keeps its file 90 days: a link shared last week still shows it, and Facebook keeps pictures by address.

## 4. Files

`kernel/backend/kernel/{server_copy,shell,app,worker,modules}.py`, `kernel/web/src/seo/Seo.tsx`, the site template's `worker.py`; `modules/seo/`; `AGENT-GUIDE.md`, SPEC 6, 7 and 9, decision 0149, `updates.json`, `docs/progress.json`.

## 5. Limits

- 5,000 pages a look, the sitemap's first. It says when there were more.
- A title or a description in the site's own code (its home page, say) is changed there: the page says so, and there's no field for it here.
- What Google will show is Google's to choose. This shows what the site offers it.
- With no public bucket, no picture can be made, and the page says so.

## 6. Verify

- Kernel: `read` against the shell for every kind of answer, on one app; a picture in the head, never over a page's own; a failed source leaves the site's card; the worker with and without the site's pages; `<Seo>` leaves a made picture where it is on the first page and drops it on the next.
- Module: each fault seen on a page that has it and not on one that hasn't; the same title on two pages, then fixed on one; a page that fails to open doesn't stop the look; a page gone; a title changed, its picture drawn again; storage off; permissions.
- Playwright: the page in both themes at 1440 and 390, axe, the dialog by keyboard, a picture made and seen in the page's own head.

## 7. The choices made here, easy to change later

1. **It reports and links; it doesn't rewrite.** A second place to type a page's title would fight the editor's own field, and the web app would put the page's own title back as it loads. If owners want it for code pages, that's 0.2.0.
2. **Pictures are drawn from the title, with no AI:** free, the same every time, right on the first try.
3. **The switch starts off.** A new picture on every shared link is a look, and looks are the owner's.
4. **No score out of 100.** A number invites chasing it. Ready, or what's missing.
