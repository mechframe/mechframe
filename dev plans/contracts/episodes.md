---
feature: The episodes module, a page for each video a site puts out: its title, YouTube link, date and summary, and optionally the thing it's about (a dish, a product, a release), linked both ways. Nothing loads from YouTube until a visitor presses Play, every time
status: approved
approved: 2026-12-29, the owner, with its merge ("Yes, merge when checks pass"), on the recommended answers in §8
plan: asked for by the owner for a food site built on MechFrame (2026-12-29); not on `docs/plans/module-roadmap.md` before this
pr: two, embeds 0.1.3 (the facade every time) then episodes 0.1.0, their numbers read from GitHub after each push; decision 0121; migration `episodes_0001`
---

# Contract: `episodes`

## 1. Goal

A site that puts out videos gives each one a page of its own, with an address to share, words a search engine reads and a link to what the video is about. The owner adds one from a phone: paste the link, type a title, pick the date, go live.

**Next to the modules already here:**
- `featured` keeps the list one homepage player plays, with no page per video. It can feature an episode (hook 11, below).
- `portfolio` shows a video as a piece of visual work, credited to its artist. A show with dated episodes about things isn't that.
- `media` holds the site's own video files. An episode is YouTube's in 0.1.0.
- The roadmap's `video` (member-only streams) and `podcast` (audio, a feed) stay modules of their own.

## 2. Interfaces

### embeds 0.1.3 (its own PR, first)

`Embed` draws the facade only until the visitor has once allowed YouTube on the site; after that every player loads with its page. An episode has to wait for Play each time, so `Embed` takes two more props, both optional, and nothing changes for a page that gives neither:
- `facade`: `"once"` (today's, the default) or `"always"`, which waits for a press on every page, whatever was allowed before and whatever CONSENT_MODE says;
- `poster`: the address of a picture of the site's own, drawn behind the facade's words.

### episodes 0.1.0 (requires the kernel, `embeds ^0.1.3` and `media`; decision 0121)

**An episode** (content type `episodes.episode`, "Episode"):

| Field | What it holds |
|---|---|
| `title` | 1 to 200 characters, one line |
| `slug` | its address, made from the title and editable, 120 at most, unique |
| `video_url` | a YouTube link to one video or Short, read by `embeds` and kept as `https://www.youtube.com/watch?v=<id>` with its `video_id`; a playlist or another site's link is refused |
| `date` | the day it came out, today unless changed; what the list is ordered by |
| `summary` | up to 2,000, plain text, line breaks kept |
| `about` | the thing it's about, `{type, id}` as `kernel.refs` names it, or none |
| `image_id` | a picture from the library, shown before Play, or none |
| lifecycle | draft, scheduled or published, and `version` |

**What the site's code gives it** (hook 12), optional: `Options(about=("dishes.dish",))`, the types an episode may be about. Left out, staff choose among everything the modules on offer.

**Permission:** `episodes.episode.manage`, "Add, edit, publish and delete episodes" (admin, editor).

**HTTP** (`/api/episodes`).

Public reads, published episodes only:
- `GET /episodes?about_type=&about_id=&cursor=&limit=` → `{items: [LiveEpisode], next_cursor}`, newest date first; `limit` 1 to 60, 24 when left out. With `about_type` and `about_id`, the episodes about that thing, for its own page.
- `GET /episodes/{slug}` → `LiveEpisode`, or 404 `episodes.episode_not_found`.
- `LiveEpisode` is `{id, slug, title, date, summary, video: {url, video_id}, picture: Picture | null, about: {type, id, title, path} | null, path}`. `about` is there only while its own module shows the thing.

Admin (`manage`):
- `GET /admin/episodes?q=&cursor=&limit=` and `GET /admin/episodes/{id}` → `AdminEpisode`: every field, `status`, `publish_at`, `version`, `updated_at`, `path` (null while it isn't live), and `about` with `state`: `live`, `hidden` (a draft, or its module is off) or `gone` (deleted).
- `POST /admin/episodes` → 201, a draft; `PATCH /admin/episodes/{id}` `{version, ...any field}`; `POST …/publish` `{at?}`; `POST …/unpublish`; `DELETE …`.
- `GET /admin/about?type=&q=&cursor=` → the types an episode may be about, and a page of things to choose from.

Refusals: 409 `episodes.changed` and `episodes.slug_taken`; 422 `episodes.not_youtube`, `episodes.image_not_found`, `episodes.about_not_found`, `episodes.about_not_allowed`, and the schema's own.

**Pages:** the module draws `/episodes` and `/episodes/:slug`. A site that wants its own look draws the same addresses in its own code, and the site's win. The page: the title, the date, the player, the summary, and "About: Banana bread", linked. No player loads on the list.

**For a site's own pages:**
- **Web**, `@/modules/episodes/public`: `useEpisodes({ about?, limit? })`, `useEpisode(slug)`, `<EpisodePlayer episode />` (the player, waiting for Play), `EPISODES`, `episodePath(slug)` and the type `LiveEpisode`. A dish's page lists its episodes with `useEpisodes({ about: { type: "dishes.dish", id } })`.
- **Backend**, `episodes.public`: `episodes_about(db, type, id)` and `latest(db, limit=)`, for a site's own server copy; and `Options`.

**Server copy** (SPEC 9): the list, and each episode with its title, date, summary, a link to the video and one to its thing. Its JSON-LD is a `VideoObject` with the three properties Google requires (`name`, `thumbnailUrl`, `uploadDate`), `description` and `embedUrl`. With no picture, `thumbnailUrl` names YouTube's own thumbnail: only a search engine reads it, and no visitor's browser asks for it. The sitemap holds the list and each live episode.

**Hooks:** lifecycle, search (title, summary), item references (`episodes.episode`, so `featured` can show one), server copy and the seed (two invented episodes). It holds nothing about a person, so there's no export or erase. No settings, events, jobs or host variables.

**Admin screens**, one column at 390 px, under the sidebar's Content:
- **`/admin/episodes`:** each episode's picture, title, date, what it's about and a pill (Draft or Scheduled; none when live). Search, and Add an episode.
- **`/admin/episodes/<id>`:** YouTube link (the line under it says what it found: "A video on YouTube"), Title, Date, Summary, About (pick a thing, or Clear), Picture, Address; then Save, Publish or Schedule, View on the site, Unpublish and Delete, with the kit's unsaved-changes guard and save conflict. A thing that's gone or hidden says so beside its name. Since 0.1.2, History brings an earlier save back and Delete goes to Trash for 30 days (hook 15, `revisions.md`).

## 3. Data

Branch `episodes`, migration `episodes_0001`: one table, `episodes_episode` (`id`, `slug` unique with the slug rule, `title`, `video_id` checked as 11 of YouTube's letters, `date`, `summary`, `about_type` and `about_id` both or neither, `image_id`, the lifecycle's three, `version`, `created_at`, `updated_at`), indexed by status and date, and by what it's about. The picture is media's id with no foreign key, placed with `media.use`.

## 4. Files

`modules/embeds/` (0.1.3); then `modules/episodes/` whole, decision 0121 and the generated files. SPEC and the kernel don't change.

## 5. Out of scope

- The site's own video files, Vimeo, playlists, seasons and numbers, transcripts, chapters, and a feed.
- Reading the title, date or length from YouTube. That asks Google from the server; `featured` does it for titles, and it can come later the same way.
- Comments and reactions under an episode: later, through the slots they already have.

## 6. Limits to know

- YouTube learns who watches once Play is pressed. The player is `youtube-nocookie.com`'s, and the facade says "Plays from YouTube, which may set cookies."
- A changed address leaves the old one a 404: no moves are kept.
- Deleting a dish drops the link from the site at once, and the episode stays.

## 7. Acceptance

1. A draft is in no public read, search, sitemap or server copy.
2. In a browser with YouTube allowed before, opening an episode asks YouTube's hosts for nothing until Play, and then it plays.
3. An episode about a draft or deleted thing answers `about: null` in public, and says why on the admin.
4. The module works, and its tests pass, with no `dishes` installed.
5. The pages and both admin screens work at 390 px from the keyboard and pass axe; the server copy passes SPEC 16's public pages row.

## 8. Answers taken, each easy to change before a site counts on it

1. **The module draws plain pages, and a site may draw its own.** The other way, as `dishes`, is no pages at all, so every site must build them first.
2. **An episode may be about one thing.** Several would need a list and an order; one covers a video per dish.
3. **A picture is optional.** Without one the facade is the site's own frame with the title.
