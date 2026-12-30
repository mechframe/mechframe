# Changelog: episodes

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
