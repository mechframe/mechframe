# Changelog: blog

## 0.1.20

- Added: what becomes of its people in a test copy of the site (`privacy.py`'s `MADE_UP`, hook 21, decision 0168): posts are the site's own words, and stay.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.39` or later, so upgrade the kernel first.

## 0.1.19

- Added: a post's page says which of its words are the post's own (`server_copy.Page`'s `text`, decision 0161), so a site with `feeds` gives them whole to people who follow it in a reader. The page itself is the same.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.35` or later, so upgrade the kernel first.

## 0.1.18

- Changed: **Add a post** in Related posts opens the kit's window (`ItemPicker`, decision 0155), which looks as it's typed. It was a search box in the card itself. A post is never offered to itself, and one that's in says Added.
- Changed: when a post goes live is picked with the kit's `DatePicker` (decision 0158): Tomorrow at 9 AM, Friday, Monday, or a day and time of its own, then the whole of it in words, the weekday and the time zone with it. A time that's gone by, or one the clocks skip, is refused in the page.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.31` or later, so upgrade the kernel first.

## 0.1.17

- Fixed: a new post says a change isn't saved only once something is typed. Its writer, filled in as the author, counted as one, so the bar said "1 change not saved" over an empty page and leaving it asked first. Discard brings the writer back.
- Fixed: a rarer accent mark in a title goes from its address and its letter stays, as the server does it. Such a mark cut the word in two with a hyphen.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

## 0.1.16

- Fixed: the cards beside a post in its editor are as wide as their column. The search for related posts pushed all of them 46px past it, so the page slid sideways: by 2px on a computer's wide screen, 28px on a small laptop's, 9px on a 375px phone and 64px on a 320px one. Posts slid by 18px at 320px, for its own search, and doesn't.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: one in a browser, both pages from 1440px to 320px, seen failing first.

## 0.1.15

- Fixed: with the question about someone else's save open, typing their words into the post and pressing Save said "Saved." and left the question open. It closes.
- Fixed: when **Older posts** fails, in Posts and on the Blog page, what's shown stays and a note beside it says what didn't come, with Try again. Every row went before, and the page said the whole list couldn't be loaded. A list read again in vain keeps its rows too, and says so.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

## 0.1.14

- Added: **History** in a post's editor (the kernel's hook 15, decision 0134): the last 50 saves, what differs from now in words, and Bring back this version. It goes through the blog's own save, so it's checked as any save is and can itself be undone. What can't come back leaves the post as it is now there, and the note names it: an address another post took, a cover or a category deleted since, an author who may not write any more, a related post that isn't live, and what already went out when the post first went live.
- Changed: a deleted post goes to **Trash** for 30 days, and its delete dialog says so. The note after it has Undo. Restored, it's a draft with its address, its cover, its category, its related posts, the addresses that led to it and its place in the posts that listed it, wherever nobody has taken them since. Publishing it again posts it and emails it to nobody twice.
- Changed: a deleted post's cover stays "Used in" that post until the post is gone for good, so the library keeps the picture meanwhile.
- It requires the kernel `^0.1.0-dev.15` and media `>=0.2.15`: run `mechframe upgrade kernel`, then upgrade media, first. No migration, and no route or answer of the blog's own changes.

## 0.1.13

- **Stable** (decision 0091): it passes every row of SPEC 16's quality gate in CI, and SPEC is v1.0. Only its status and version change: no code, no answer and no migration.

## 0.1.12

- Changed: every date is in US order, "November 28, 2026", whatever order the reader's browser writes dates in (decision 0107; the owner's pick): a post's day on the site, in its server copy and in the admin, and the line other modules show under its title ("News, November 28, 2026").

## 0.1.11

- Changed (decision 0105, `dev plans/contracts/kernel-people.md`): authors' names and who may be one are read through the kernel's public `kernel.people`, not the kernel's own account and role tables, so the kernel may change them without breaking this module. It requires the kernel `^0.1.0-dev.2`, the first build with `kernel.people`: run `mechframe upgrade kernel` first. No answer changes.

## 0.1.10

- Requires media `>=0.1.4 <0.3`, so a site takes media 0.2.0's videos with it; it uses nothing of media's that changed (decision 0083).

## 0.1.9

- Comments under its posts (decision 0069): the post page draws the kernel's `CommentParts` after the article, where the Post board draws the section; a post's "Allow comments" is its item reference's `open`, so turned off its comments stay and take no more; and its server copy names the post (`Page.thing`), so its approved comments join what crawlers read. With `comments` off it draws nothing there.

## 0.1.8

- Its posts as item references (hook 11, `refs.py`): `blog.post` ("Posts"), drafts too, each with whether the site shows it now, so `reactions` can ask whether a post takes a reaction and a featured slot may hold posts. The post page draws the kernel's `ReactionParts` after the body, where the Post board draws the row (decision 0068), and `LivePost` carries the post's `id`. With `reactions` off it draws nothing there.

## 0.1.7

- Draw a cover, as the AdminPost board draws it (VM Website Dev 22's C1 to C3): Custom's two switches sit in the kit's switch rows, touching with a rule above each, not 16px apart. A failed draw says so at the small size and 400, in the font's own line and the danger colour, as Write with AI's dialog does, not as a field's error. Change it sits level with What to change's bottom, 10px from it.

## 0.1.6

- `/blog` holds back on a first load until its posts and its categories answer. `<main>` stays empty meanwhile, so the frame draws the footer under the list and doesn't move it as the list arrives (decision 0066). A phone measured 0.04 of layout shift before, and 0.06 at 1440. Choosing a category keeps the page and its chip's focus while that category's read runs.

## 0.1.5

- The post editor draws the kernel's `ShareParts` after After publishing (decision 0067): with `social` on, its Share card shares a live post to the site's channels through Buffer. Blog imports nothing of social, and draws nothing there without it.

## 0.1.4

- Generated covers (decision 0065, `dev plans/contracts/blog-covers.md`): Draw a cover in the editor's Cover image block, for someone holding `kernel.ai.write` and `media.image.upload` while a key works and media's storage is on. Claude draws an SVG from the post as it stands, in Editorial, Signal, Minimal or Custom, in the site's colours and with its name in the corner if asked; the kernel cleans it to an allowlist (`kernel.svg`), and Use this cover keeps it in the media library as a 2400 × 1260 PNG with its alt text (`media.public.store`), placed as the post's cover. `GET /admin/covers` says whether storage is on, `POST /admin/covers/draw` draws (one call against the AI's budget, its one repair try included), answering the SVG and a preview the kernel rendered as the PNG will be, and `POST /admin/covers` keeps it (422 `blog.cover_refused`). It requires media `^0.1.4`. The task, its styles and the wordmark are VybeSite's, lifted from `services/anthropic_service.py` at `8be91df`.

## 0.1.3

- `blog.post.published` is version 2: it carries the post's `summary` ("" when it has none), so campaigns' email holds it. A payload refuses fields it doesn't declare, so the field is a new version (SPEC 11 and 13), and `schema/events/` holds `blog.post.published.v2.schema.json` in v1's place.
- The editor's crossed saves, closed as pages' were in 0.1.1 (#138): a retry, and the save after a conflict's choice, carry the fields known to be the person's, so a field typed back to its saved value is still asked about if that save meets another; and both read the form they send at once, so a second conflict never takes someone else's change for the person's and sends it back.

## 0.1.2

- The editor hands its Title, Summary (300) and search fields to the kernel's Write with AI (decision 0058), so its Titles, Summary and Search words fill them; Draft and Rewrite work in the body. `blog.public`'s dates are ISO text, as `kernel.answers.When` says (MODULE.md, "Extension points").

## 0.1.1

- Its public surface, for a site whose own Blog and Post pages replace blog's: `web/public.ts` (`usePosts`, `usePost`, `useCategories`, `isMoved`, `pathOf`, `day` and the answers' types, as `@/modules/blog/public`) and `blog.public` (`posts`, `newest`, `post`, `categories`, `path`) for its server copy, each the API's answer. blog's own pages read through the same hooks (MODULE.md, "Extension points").

## 0.1.0

- First version: posts in Markdown with a slug under /blog, moves that never chain, one category from the kernel's `blog_category` terms, a cover from the media library, an author, up to three related posts, the board with its Categories card and the editor, the server copy, `blog.post.published` once a post, and the lifecycle, taxonomy, search, seed, privacy and dashboard hooks (`dev plans/contracts/blog.md`).
