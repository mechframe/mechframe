# episodes

A page for each video a site puts out: its title, its day, its YouTube player, a few words, and what it's about, linked both ways. The contract is `dev plans/contracts/episodes.md`; decision 0121 records the module.

## What it does

An editor pastes a YouTube link, types a title and publishes, now or at a time to come (the kernel's lifecycle). An episode has an address under `/episodes/` (made from the title, editable), the day it came out, a summary, an optional picture from the media library and, optionally, one thing it's about: a dish, a product, a release, whatever the modules on offer through the kernel's item references. The link is read by `embeds` and kept as the video's watch address, so two links to one video are the same.

**Nothing loads from YouTube until a visitor presses Play, on every page,** whatever they allowed before and whatever `CONSENT_MODE` says (embeds 0.1.3's `facade="always"`). Before that the page shows the episode's own picture, or a plain tile; YouTube's thumbnail is never asked for by a visitor's browser.

The thing an episode is about shows on the site only while its own module shows it. The admin says why it doesn't: "Banana bread (not on the site yet)", "Something that's been deleted", "Something from a feature that's off". Deleting the thing keeps the episode.

The editor's History (0.1.2) lists the last 50 saves and brings one back, and a deleted episode waits in Trash for 30 days: both through the kernel's hook 15.

## Use when / avoid when

- Use when: the site puts out videos on YouTube and wants a page and an address for each.
- Use when: a video is about something the site shows, such as a dish, a product or a release, and each should link to the other.
- Use when: nothing may load from YouTube until a visitor presses Play.
- Avoid when: one player on the homepage lists the videos and none needs a page; use `featured`, which can also show an episode.
- Avoid when: the video is the work itself, credited to its artist; use `portfolio`.
- Avoid when: the site hosts its own video files; use `media`.

## What it adds

- **Routes**, under `/api/episodes`:
  - public, published episodes only: `GET /episodes?about_type=&about_id=&cursor=&limit=` (newest date first, 24 a page, 60 at most; with a thing, the episodes about it) and `GET /episodes/{slug}` (404 `episodes.episode_not_found`);
  - `episodes.episode.manage`: `GET /admin/episodes?q=&cursor=&limit=`, `POST /admin/episodes` (201, a draft), `GET`, `PATCH` (with `version`) and `DELETE /admin/episodes/{id}`, `POST /admin/episodes/{id}/publish` (`{at?}`) and `/unpublish`, and `GET /admin/about?type=&q=&cursor=` (the types an episode may be about, and a page of one type's things);
  - refusals: 409 `episodes.changed` (with the episode as it is now) and `episodes.slug_taken`; 422 `episodes.not_youtube`, `episodes.image_not_found`, `episodes.about_not_found`, `episodes.about_not_allowed` and the schema's own.
- **Public pages:** the list at `/episodes`, an episode at `/episodes/:slug`, and Episodes in the site's header. A site that wants its own look draws the same addresses in its own code, and the site's win. The server copy answers both, with a `CollectionPage` for the list and a `VideoObject` for an episode, and the sitemap lists them.
- **The admin pages**, under the sidebar's Content: `/admin/episodes` (each episode's picture, title, state, date and what it's about; search by title) and `/admin/episodes/:id` (`new` for a new one), the editor, with the kit's unsaved-changes guard and save conflict.
- **Table:** `episodes_episode` (migration `episodes_0001`, branch `episodes`).
- **Permission:** `episodes.episode.manage` (admin, editor).
- **Hooks:** lifecycle and search (`episodes.episode`: title and summary), item references (`refs.py`, "Episodes", so `featured` can show one), server copy, versions and the trash (0.1.2, hook 15: `episodes.episode`, every save of what the editor saves; a deleted episode held for 30 days, its picture with it), and the seed (two live episodes and a draft, on the Blender Foundation's open films).
- **Events, jobs, notifications:** none.

## Settings and env vars

None. A site's code may narrow what an episode is about, in its `app/site/options.py` (hook 12):

```python
from episodes.public import Options

OPTIONS = {"episodes": Options(about=("dishes.dish",))}
```

Left out, staff choose among everything the modules on offer; `about=()` means an episode is about nothing, and the editor doesn't ask.

## Install notes

`mechframe add episodes` (it needs `media`, 0.2.15 or later, since an episode's versions name its picture with `names`, and `embeds` 0.1.3), then the migrations. The site's CSP already allows `youtube-nocookie.com`'s player, which embeds declares.

## Extension points

- **Web, `@/modules/episodes/public`:** `useEpisodes({ about, limit })` (the published episodes a page at a time, all or those about one thing), `useEpisode(slug)`, `EpisodePlayer` (the player, waiting for Play), `EpisodeCard` (`level` 2 or 3), `EPISODES`, `episodePath(slug)`, `dayWords(day)`, and the types `LiveEpisode`, `EpisodeList` and `EpisodePicture`. A dish's own page lists its videos:

  ```tsx
  const pages = useEpisodes({ about: { type: "dishes.dish", id: dish.id } });
  ```

- **Backend, `episodes.public`:** `episodes_about(db, type, id, limit=)` and `latest(db, limit=)`, each episode as the public read answers it, for a site's own server copy; and `Options`.
- `refs.py` gives `episodes.episode` to any module that points at things through `kernel.refs`.

## Known limits

- YouTube learns who watches once Play is pressed. The player is `youtube-nocookie.com`'s, and the tile says "Plays from YouTube, which may set cookies."
- YouTube only: no Vimeo, no files of the site's own, no playlists, seasons, transcripts or feed.
- The title, date and length aren't read from YouTube: the editor types them.
- An episode is about one thing at most.
- With no picture of its own, an episode's JSON-LD names YouTube's thumbnail, since a search engine asks for one; no page draws it.
- A changed address leaves the old one a 404: no moves are kept.
- A version is what the editor saves, so bringing one back never publishes or unpublishes an episode.

## Source and license

New code for MechFrame, proprietary (decision 0008).
