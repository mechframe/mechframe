# seo

Shows how every public page of the site looks on Google and when its link is shared, says what's missing and why it matters, and makes a picture for the pages with none. The contract is `dev plans/contracts/seo.md`; the kernel's half, which lets a module read the site as a visitor gets it, is decision 0149.

MechFrame already writes each page's head tags, words, sitemap, `robots.txt` and `llms.txt` (SPEC 9). This is where someone sees how it all came out.

## What it does

**It looks at the site.** Each page the sitemap lists is read as a visitor who isn't signed in gets it, inside the site itself: no request leaves it, and nothing asks Google. It looks when staff press the button, a minute after something goes live or comes down, and each night.

**It says what a page lacks,** the worst first:

| It says | When |
| --- | --- |
| Doesn't open | It's in the sitemap, and answers a 404, a move or a failure |
| No title, No description, No heading, No words | The page has none |
| Same title, Same description | Another page says the same |
| Hidden | It asks search engines to leave it out, yet the sitemap lists it |
| No picture | Neither the page nor the site has one to share it with |
| Pictures with no words | An image among its words has no `alt` |
| Long title, Long description | Over 70 and 160 characters, where the end may be cut |

A page with none of these is **Ready**. There's no score: a number invites chasing it.

**The page,** `/admin/seo`: how many pages are ready; what the whole site leans on (search engines let in, its description, share image and logo, AI crawlers), with a way to Settings; then the pages, searched by title or address and filtered by what they lack. A page opened shows its Google result and its shared link, each thing to fix with why, and a way to its editor.

**Share pictures.** 1200 × 630: the page's title and the site's name in the theme's own colours, drawn on the server from the kernel's typeface. No AI and no cost. One is made by hand from a page, or for every page that has none, with one switch, which starts off. It's used only while the page has no picture of its own, and drawn again when the title changes.

## Use when / avoid when

- Use when: an owner wants to see what Google and a shared link will show, page by page.
- Use when: the site has more pages than anyone checks by hand: posts, products, releases, profiles.
- Use when: links to pages with no picture of their own have to look good when they're shared.
- Avoid when: you want keywords, rankings or visitor numbers. Nothing here asks Google anything.
- Avoid when: you want broken links found. That's `link-check`.

## What it adds

- **Routes**, under `/api/seo/admin`: `GET /site`, `GET /pages` (`show`, `q`, `cursor`; 50 a page), `POST /look` and `POST /pages/look` for `seo.page.read`; `PUT /pictures`, `DELETE /pictures` and `PUT /pictures/rule` for `seo.picture.write`. Refusals: `seo.page_not_found` and `seo.no_picture` (404), `seo.has_picture` (409), `seo.cannot_draw` (422), `seo.picture_failed` (502), `seo.storage_off` and `seo.not_served` (503).
- **Tables:** `seo_page`, `seo_picture` and `seo_look` (migration `seo_0001`, branch `seo`). None says anything about a person, and none keeps a page's words.
- **Permissions:** `seo.page.read` and `seo.picture.write`, admin's and editor's to start with.
- **Jobs:** `seo.look` (07:40 UTC, and when asked), `seo.clear` (08:10 UTC, pictures nobody uses any more) and `seo.draw` (the pictures the switch asks for, a few at a time).
- **In every page's head:** the made picture, through `server_copy.py`'s `PICTURES`.
- **Dashboard,** under Needs you: a danger when a page in the sitemap doesn't open; a warning when pages have no title or no description.
- **Audit log:** a picture made or taken off, and the switch.
- **Admin page:** `/admin/seo`, SEO in the sidebar (slot `nav.admin`). No public or account pages, and no email.
- **Events:** it hears `kernel.content.published` and `kernel.content.unpublished`, and sends none.

## Settings and env vars

| Setting | Default | |
| --- | --- | --- |
| `make_pictures` | off | Make a picture for every page that has none |
| `colours` | Machined Light's | What they're drawn in: the theme's own, read when the switch is turned on |

Both are saved on the SEO page alone, which knows the theme's colours. No variables of its own. Pictures need the kernel's storage with its public bucket (`STORAGE_PUBLIC_BUCKET`, `STORAGE_PUBLIC_URL`); without it the rest works, and the page says so.

## Install notes

`mechframe add seo`, migrate, deploy, then **Look at the site**. It needs the kernel at `0.1.0-dev.19`.

- **A site whose jobs run in a process of their own** gives `create_worker` its pages: in `backend/app/worker.py`, `create_worker(..., site=SITE)`, the same `site` that `create_app` is given. A site made from the template since `0.1.0-dev.19` does. Without it the page says that its jobs can't read the site.
- **Nothing a visitor sees changes** until someone makes a picture or turns the switch on.
- While `ROBOTS_NOINDEX` is on, the page says the site asks search engines to stay away. That's right until it opens.

## Extension points

- **"Edit it"** goes to the editor a module names for the thing: its `revisions.Source`'s `link`, found through its search source (`server_copy.editors`). A module with both has it already.
- A page's own picture is its `server_copy.Page`'s `image`, and always wins.
- `public.py` and `public.ts` offer nothing.

## Known limits

- It reports and links; it doesn't rewrite. A title or a description is changed where the page is written, and for a page in the site's own code that's the code.
- The first 5,000 pages of the sitemap are looked at. It says when there were more.
- What Google shows is Google's to choose. It cuts a title or description by width, so the lengths here are a guide.
- An app that has shown a link before may keep its old picture for days. A picture that's replaced keeps its file 90 days for that reason.
- A title in letters the typeface doesn't have, Japanese or Arabic say, gets no picture, and the page says so.

## Source and license

New code for MechFrame, written to `dev plans/contracts/seo.md`. The owner's code, proprietary (decision 0008). The typeface in the pictures is the kernel's Inter (SIL Open Font License). No new package.
