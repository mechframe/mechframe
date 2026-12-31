---
feature: feeds 0.1.0, what's new on the site as RSS
status: built to; the owner reviews it with its pull request
approved: 2026-12-30, the owner rated the module Must; 2026-12-31, picked it to be built next. The choices below are this contract's own (§7)
plan: docs/plans/module-roadmap.md, wave 1; `podcast` (wave 2c) needs the kernel's half
---

# Contract: `feeds`

## 1. Goal

Someone who follows sites in a reader (Feedly, NetNewsWire, Thunderbird, a Slack channel) gives it the site's address, and every new post, episode and release turns up there. Nobody has to sign up, and nobody has to remember to send anything.

**What MechFrame already does,** and this doesn't do again: the newsletter (`campaigns`), and the sitemap for search engines.

## 2. Interfaces

**The feeds,** public, RSS 2.0:

| Address | Holds |
| --- | --- |
| `/feed` | Everything new, whatever module it's from, the newest first |
| `/feed/<module>` | One module's: `/feed/blog`, `/feed/episodes`, `/feed/discography` |

- Any module whose content goes live through the kernel (hook 1) and is found by search (hook 3) has a feed, with nothing written for it: posts, episodes and releases, and dishes, photo albums, beats, portfolio pieces and products too.
- **An item** is its title, its address, the day it first went live, its description and its picture, the ones a shared link shows, and, where its page says which words are its own (a post does), the whole text. It keeps one id for good, so a post renamed or put back isn't new again.
- A reader given any page's address finds them: each public page's head names them.
- `/feed` is where WordPress keeps its own, so people who follow a site that moves here from WordPress keep getting it.

**Admin page** `/admin/feeds`, "Feeds": each feed's address with **Copy**, and the newest thing in it; a switch for each kind, and one that's off has no feed of its own either; "The whole text of each post" and "How many things a feed holds".

| Route, under `/api/feeds/admin` | |
| --- | --- |
| `GET /feeds` | The feeds, each kind and whether it's in, and the two choices |
| `PUT /feeds` `{version, kinds, whole, most}` | Changed: 409 `kernel.settings_conflict` when somebody else saved the same thing first |

One permission, `feeds.feed.manage`, admin's and editor's to start with, by the module's own migration.

**`feeds.public`**, for a module that makes a feed of its own (`podcast`): `rss(channel, items)` with `Channel`, `Item` and `Enclosure`, which escapes every value and leaves out what XML can't hold.

**New in the kernel** (additions, SPEC 1.30, decision 0161, `0.1.0-dev.35`):

- **Hook 19, `server_copy.py`'s `MADE_FILES`,** a `server_copy.Files`: what a module answers at the addresses its module.json's `routes.files` lists, a file it makes rather than a page. `file(db, path, params)` answers a `File(body, media_type)`, a `Moved` or None; `alternates(db)` names the ones each public page's head tells readers of. Every other address is the kernel's, and `/api/` is closed to crawlers, so a feed had nowhere to be.
- The kernel sends one with an `ETag`, and a 304 to a reader that has it already. `server_copy.read` answers `file` for it. It's never in the sitemap.
- **`lifecycle.kinds(db)`** and **`lifecycle.newest(db, types, each=)`**: what the modules on publish, and the last so many of each kind that the public may see, the newest first.
- **`Page.text`** and `Preview.text`: the thing's own words whole, without its title or what's around them. blog 0.1.19 gives a post's. `Preview.image_from` says whether a picture is the page's own or the site's, so a feed shows only a thing's own.
- **In the app,** a link to an address that's a file opens it, where it showed a page not found.

## 3. Data

No table, and one migration, for the permission. The settings: `left_out`, the kinds not in the feeds; `whole`; `most`. Nothing about a person, so no `privacy.py`; who follows a feed isn't counted.

## 4. Files

`kernel/backend/kernel/{server_copy,shell,lifecycle,app,modules}.py`, `kernel/web/src/app/movedOn.ts`, `schema/module.schema.json`; `modules/feeds/`, `modules/blog/`; `AGENT-GUIDE.md`, SPEC 5, 6, 7 and 9, decision 0161, `updates.json`, `docs/progress.json`.

## 5. Limits

- 10 to 50 things in a feed, 20 to start with. RSS has no second page.
- What goes live or is taken down shows at once, and a word changed in something that's there within a minute: a feed is kept that long. A reader shows it when it next asks, often within the hour.
- What a reader has already, it keeps: taking a post down doesn't take it back.
- No podcast feed: Apple's and Spotify's tags and the audio are `podcast`'s, through `feeds.public`.
- No link is drawn on the site: readers find the feeds by themselves. A site that wants one puts `<a href="/feed">` in its footer.

## 6. Verify

- Kernel: a file at a fixed address and at one with a `:name`; before a page's looser pattern, never over a page's own; a module off; a move; a 404; a 304; HEAD; one that fails; the start's refusals; the head's links, escaped; `read`; never in the sitemap. `newest` over two modules, one off, drafts and scheduled left out.
- Module: the XML read back by a parser with every awkward character; ids that stay; a thing whose page is gone; a module off; the whole text with its links made whole; the choices saved, and saved by two at once; permissions.
- Playwright: a post published, found from the home page's head, read in the feed, taken out of it by the switch; the page in both themes at 1440 and 390, axe.

## 7. The choices made here, easy to change later

1. **Everything that goes live is in, but for plain pages** (a privacy policy isn't news). Each kind has a switch.
2. **The whole text of a post,** as WordPress does it. One switch makes it the description alone, so people come to the site to read.
3. **`/feed`,** not `/rss.xml`: it's what an old WordPress site's readers already ask for.
4. **Editors may change it.**
