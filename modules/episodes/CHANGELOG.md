# Changelog: episodes

## 0.1.4

- Changed: "What's it about?" is the kit's window (`ItemPicker`, decision 0155): every kind of thing is searched at once as it's typed, with a chip for each kind. The kind had to be picked first, then Search pressed.
- Changed: when an episode goes live is picked with the kit's `DatePicker` (decision 0158): Tomorrow at 9 AM, Friday, Monday, or a day and time of its own, then the whole of it in words, the weekday and the time zone with it. A time that's gone by, or one the clocks skip, is refused in the page.
- Changed: the day it was filmed offers Today and Yesterday, and says its weekday.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.31` or later, so upgrade the kernel first.

## 0.1.3

- Fixed: when **Load more** fails, in Episodes, on the site's list and in "What's it about?", what's shown stays and a note beside it says what didn't come, with Try again. Every row went before, and the page said the whole list couldn't be loaded. A list read again in vain keeps its rows too, and says so.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes.
- Tests: each seen failing first.

## 0.1.2

- Added: **History** in an episode's editor (the kernel's hook 15, decision 0134): the last 50 saves, what differs from now in words, and Bring back this version. It goes through the module's own save, so it's checked as any save is and can itself be undone. What can't come (an address another episode took, a picture deleted since, what it was about once that's deleted or its module is off) leaves the episode as it is now there, and the note names it.
- Changed: a deleted episode goes to **Trash** for 30 days, and its delete dialog says so. The note after it has Undo. Restored, it's a draft with its id, its address, its picture and what it's about.
- Changed: a deleted episode's picture stays "Used in" that episode until the episode is gone for good, so the library keeps the picture meanwhile.
- It requires the kernel `^0.1.0-dev.15` and media `>=0.2.15`: run `mechframe upgrade kernel`, then upgrade media, first. No migration, and no route or answer of the module's own changes.
- **To upgrade:** copy the module's files again over the site's.

## 0.1.1

- Fixed: in an episode's editor, when someone else had saved first and "Use theirs" was picked for every field, the question stayed up and the fields stayed locked until "Back to the form". It goes away now, with theirs in the fields.
- **To upgrade:** copy the module's files again over the site's. No migration.

## 0.1.0

- The first build (`dev plans/contracts/episodes.md`, decision 0121):
  - an episode is a YouTube video with a title, an address, a day, a summary, an optional picture from media and one optional thing it's about, drafted, scheduled and published through the kernel's lifecycle;
  - its player waits for Play on every page, whatever the visitor allowed before (embeds 0.1.3's `facade="always"`), so nothing is asked of YouTube until then;
  - the list at `/episodes` and an episode at `/episodes/:slug`, with their server copy (`CollectionPage`, `VideoObject`, the sitemap), which a site may draw itself on `public.ts`'s hooks;
  - Content › Episodes and its editor, with a picker of what the video is about;
  - `Options(about=)` for the types an episode may be about (hook 12), search, item references (`episodes.episode`) and the seed;
  - `public.py`'s `episodes_about` and `latest`, and `public.ts`'s `useEpisodes`, `useEpisode`, `EpisodePlayer` and `EpisodeCard`.
