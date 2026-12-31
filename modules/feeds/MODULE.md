# feeds

What's new on the site as RSS, for people who follow sites in a reader: everything at `/feed`, and one feed for each module. The contract is `dev plans/contracts/feeds.md`; the kernel's half, hook 19 and `lifecycle.newest`, is decision 0161.

## What it does

**The feeds,** RSS 2.0, for anyone:

- `/feed` holds everything new, whichever module it's from, the newest first. It's where WordPress keeps its own, so people who followed the older site keep getting this one.
- `/feed/<module>` holds one module's: `/feed/blog`, `/feed/episodes`, `/feed/discography`.
- Any module whose things go live through the kernel (hook 1) and are found by search (hook 3) has one, with nothing written for it. Plain pages are out to start with: a privacy policy isn't news.
- A reader given any page's address finds them: each public page's head names them.

**A thing in a feed** is its title, its address, the day it first went live, its description, its own picture and what sort of thing it is, as a shared link shows them. A post carries its whole text, with every link and picture's address made whole. Its id never changes, so one renamed, or taken down and put back, isn't new again.

**The page,** `/admin/feeds`, "Feeds":

- **The site's feed:** its address, to copy.
- **What's in it:** each kind of thing the site publishes, its newest, a switch, and its own feed's address. A kind that's off is in no feed, and its own is a page not found.
- **How much it says:** the whole text of each post, or its description alone, so people come to the site to read; and how many things a feed holds, 10 to 50.
- Each choice is saved as it's made.

**How fresh it is.** What goes live or is taken down shows at once. A word changed in something that's there shows within a minute. A reader asks again when it likes, often every hour, and is told when nothing's new.

## Use when / avoid when

- Use when: the site publishes posts, episodes, releases or anything else that goes live over time.
- Use when: it replaces a WordPress site, whose readers already ask for `/feed`.
- Use when: what's new should turn up somewhere else by itself, such as a Slack channel or an automation.
- Avoid when: nothing on the site goes live over time.
- Avoid when: you want a podcast on Apple or Spotify. That's `podcast`, which makes a feed of its own.
- Avoid when: you want to email people what's new. That's `campaigns`.

## What it adds

- **Files it makes** (hook 19, `routes.files`): `/feed` and `/feed/:module`.
- **Routes**, under `/api/feeds/admin`, both for `feeds.feed.manage`: `GET /feeds`, and `PUT /feeds` (`version`, `kinds`, `whole`, `most`), which answers 409 `kernel.settings_conflict` when someone else changed the same thing first.
- **Permission:** `feeds.feed.manage`, admin's and editor's to start with (migration `feeds_0001`, branch `feeds`).
- **Admin page:** `/admin/feeds`, Feeds in the sidebar (slot `nav.admin`).
- No table, no job, no email, no event, and no page of its own on the site. Nothing about a person: who follows a feed isn't counted.

## Settings and env vars

No env var. Three settings, changed on Feeds alone: `left_out`, the kinds that are in no feed (`pages.page` to start with; a module added later is in); `whole`, a post's whole text (on); and `most`, how many things a feed holds (20).

## Install notes

`mechframe add feeds`, migrate, deploy. It needs the kernel at `0.1.0-dev.35`, and `blog` at 0.1.19 for a post's whole text: an older one gives its description alone.

`SITE_URL` has to be the address people use, since every address in a feed is made of it.

No link is drawn on the site. One that wants it puts `<a href="/feed">RSS</a>` in its footer.

## Extension points

- **A module's things are in** once its `content_types` entry has `lifecycle: true` and `search: true`. What each says is its page's: the title search shows, and the description and picture its server copy gives. A page that says which words are the thing's own (`server_copy.Page`'s `text`) has them in the feed whole.
- **What its feed is called** is the word its item references use for many (`refs.py`'s `label`, "Albums"), or the module's name.
- **`feeds.public`:** `rss(channel, items)`, with `Channel`, `Item` and `Enclosure`, for a module that makes a feed of its own. It escapes every value, leaves out what XML can't hold, and makes the addresses in an item's words whole.

## Known limits

- RSS has no second page, so a feed is the newest things and never the whole archive.
- What a reader has already, it keeps: taking a post down doesn't take it back.
- A browser shows a feed as the text it is.
- Only a post gives its whole text so far. The rest give their description, with their picture.
- A thing whose page isn't there, such as a beat before its store opens, is left out until it is.

## Source and license

New code for MechFrame, written to `dev plans/contracts/feeds.md`. The owner's code, proprietary (decision 0008). No new package.
