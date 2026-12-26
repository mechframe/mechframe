---
feature: Uploaded video, and Players' Upload a track and the site's own players (VM Website's asks C, P1 and P2)
status: approved
approved: 2026-11-29, as recommended ("Approve as recommended"): §8's seven answers
plan: `dev plans/done/2026-11-28-next-session-m4p-video-players.md` §4, 2 and 3; then `dev plans/2026-11-29-next-session-m4q-comments-videos.md`
pr: — (each read from GitHub just before its push)
---

# Contract: video and players

## 1. Goal

The owner, 2026-11-27: "a normal video player that will play uploaded video files if youtube links are not available", and, from their first use of Players on staging (2026-11-28), "that should be a way that people can upload tracks" and "how in the world is the system supposed to know where to put the player?". Afterwards:
- **C.** Staff upload an MP4 or WebM of up to 500 MB into Media's new Video tab, straight to the bucket, with a title, a poster, captions and an optional YouTube link. Players' Videos tab picks it beside YouTube's links. The homepage and `/videos` play it in the site's own player when it has no YouTube link, one thing at a time with the music.
- **P1.** Players' Add track has "Upload a track". Each file becomes a single in Music, is added to the player's list, and goes on the site once its stream file is made ("Live when ready").
- **P2.** The site names its own players in its code, with where each shows. They exist on a fresh database with no seed, Players says "Shows on …" on each, and there's no New player or Remove.

The sources are VM Website's `dev plans/2026-11-28-ask-c-uploaded-video.md` and `2026-11-28-ask-players-places-upload.md` (at `0d9f136`), with the boards AdminMedia, AdminPlayers (canvas 125), Main and Videos. Two answers differ from the asks: §8, 3 and 5.

## 2. Interfaces

**A. The kernel: uploads straight to the bucket** (decision 0080, amending 0054; §8, 1). New `kernel.uploads`; no kernel route, since each module answers through its own:
- `await uploads.begin(db, *, module, key, content_type, size, max_bytes, public, filename, by) -> Ticket`: `Ticket {id, url, headers, expires_at}`, a signed PUT for that one key whose signature fixes its `Content-Type` and `Content-Disposition: attachment` (and `Content-Length` where the store signs it). The browser has 15 minutes to start it (`LINK_SECONDS`); the ticket lives 24 hours (`TICKET_HOURS`). 413 `kernel.upload_too_large` over `max_bytes`, STORAGE_MAX_BYTES or `MAX_DIRECT_BYTES` (2 GiB); 503 `kernel.storage_off`.
- `await uploads.finish(db, ticket_id, *, module, by, looks_like: Callable[[bytes], bool]) -> Landed`: `Landed {key, size, content_type, public}`. It reads what landed (`storage.head`) and its first 4 KB (`storage.peek`): a size or type that differs, or bytes `looks_like` refuses, delete the file and answer 422 `kernel.upload_mismatch`. 404 `kernel.upload_not_found` for another person's, another module's or an expired ticket; 409 `kernel.upload_missing` when nothing has landed yet. The ticket goes in the module's transaction.
- `await uploads.cancel(db, ticket_id, *, module, by)`: the file, if any, and the ticket.
- `kernel.storage` gains `signed_put(key, *, content_type, size, public, filename, expires_in) -> str`, `head(key, *, public) -> StoredFile | None` and `peek(key, n, *, public) -> bytes | None`.
- The job `kernel.prune_uploads`, hourly: expired tickets and their files.
- **The CSP** gains `connect-src` for STORAGE_ENDPOINT_URL's origin while storage is set, for the browser's PUT.
- **The owner's step at Cloudflare** (once, on the public bucket, R2 › bucket › Settings › CORS policy), for the PUT and for captions a `<track>` reads from another origin: `[{"AllowedOrigins": ["https://vybesite.com"], "AllowedMethods": ["PUT", "GET", "HEAD"], "AllowedHeaders": ["content-type", "content-disposition"], "ExposeHeaders": ["ETag"], "MaxAgeSeconds": 3600}]`, with each site address that uploads.

**B. Hook 11 gains uses and uploads** (decision 0081; §8, 2 and 3). Both optional: a module that gives neither loses nothing.
- **Uses, on the server.** A module that points gives `USES` in its `refs.py`, each a `refs.Pointer`: `async def uses(self, db, type: str, ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, list[refs.Use]]`, `Use {label, link}`. `await kernel.refs.uses(db, type, ids)` asks every pointer of the modules on. featured 0.2.0 gives one: every placement of the item, whatever its dates, as `Use("Videos player", "/admin/featured?slot=videos")`.
- **Uploads, in the web.** A new slot, `refs.upload: RefUploadEntry[]`, read with `useSlot`, never a `SlotOutlet`:
  `RefUploadEntry = {type: string; label: string; hint: string; into: string; accept: string; multiple: boolean; permission: string; lazy: () => Promise<{default: RefUploader}>}`;
  `RefUploader = {upload(file: File, sent: (bytes: number) => void, signal: AbortSignal, waiting?: (waiting: boolean) => void): Promise<{id: string; title: string}>; readiness?(id: string, signal: AbortSignal): Promise<{percent: number | null; words: string; failed: boolean} | null>}`.
  An entry shows to whoever holds its `permission`; `upload` throws an `ApiError` whose words go on the file's row; `readiness` answers null once the thing is ready.

**C. The kernel: options from the site's code** (decision 0082, hook 12; §8, 4). A module that takes them gives `SITE_OPTIONS`, the type it takes, in its `__init__.py`. The site gives `create_app(..., options=OPTIONS)` and the worker's `assemble(..., options=OPTIONS)` one mapping, `OPTIONS: dict[str, object]` in the template's new `app/site/options.py` (empty by default). The start refuses an id that isn't installed, a module that takes none, or a value that isn't its type. `kernel.site_options(module_id)` answers it, or None.

**D. media 0.2.0: videos** (decision 0083; requires `embeds ^0.1`, §8, 7). Permissions `media.video.upload` and `media.video.manage` (admin, editor). Under `/api/media`:

| Route | Access | What |
|---|---|---|
| `POST /admin/videos/uploads` | upload | `{filename, content_type, size}` → 201 `VideoTicket` (A's `Ticket`); 413 `media.video_too_large` past 500 MB, 415 `media.not_video` for a type that isn't `video/mp4` or `video/webm` |
| `DELETE /admin/videos/uploads/{id}` | upload | Cancel → 204 |
| `POST /admin/videos` | upload; multipart, `BODY_LIMITS` 5 MB | `upload_id`, `title`, `duration_ms`, `width`, `height` and the `frame` file → 201 `Video`; the bytes must start as MP4 (`ftyp`) or WebM (EBML) |
| `GET /admin/videos?q=&no_captions=&cursor=` | upload | `VideoPage {items, next_cursor, no_captions: int}`, newest first |
| `GET /admin/videos/{id}` | upload | `Video`, with `used_in: [Use]` from `kernel.refs.uses` |
| `PATCH /admin/videos/{id}` | manage | `{version, title?, poster_image_id?, youtube_url?}` (null clears) → `Video`; 409 `media.changed`, 422 `media.not_youtube` |
| `PUT` / `DELETE /admin/videos/{id}/captions` | manage; `BODY_LIMITS` 2 MB | A WebVTT file of up to 1 MB → `Video`; 422 `media.not_webvtt` |
| `DELETE /admin/videos/{id}` | manage | 204, its files deleted after the commit; 409 `media.in_use` naming the uses |
| `GET /videos?ids=` | public; `Cache-Control: public, max-age=60` | `PublicVideos {items: [PublicVideo]}`, at most 50 ids |

- `Video {id, version, title, src, content_type, bytes, duration_ms, width, height, filename, poster: Poster | null, poster_image_id, captions: str | null, youtube_url, youtube_id, uploaded_by: {id, name} | null, created_at, used_in?}`; `PublicVideo {id, title, src, type, poster: {url, srcset, width, height} | null, captions, duration_ms, width, height, youtube_id}`; `Poster` is the picked image's `Picture`, else the frame's.
- **Before it uploads, the browser** reads the file in a `<video>` (length, size in pixels) and refuses one it can't play, reads an MP4's boxes and refuses video that isn't H.264 (`avc1`, `avc3`) or sound that isn't AAC (`mp4a`), and draws its first frame to a WebP of at most 1920 wide. The frame is checked as an image upload is (`pictures`) and kept as the video's own poster with its smaller copies, never listed in Images. "Use the first frame" clears `poster_image_id`.
- `refs.py`: `media.video` ("Videos"): `live` always, `image` the poster's smallest copy, `line` "Uploaded, 3:12, with captions", "Uploaded, 3:12, no captions yet" or "Uploaded, 3:12, and its YouTube link".
- **The web:** AdminMedia's tabs Images and Video, and every Video state the board draws; `refs.upload` gets "Upload a video" ("MP4 or WebM, up to 500 MB. It goes into Media too.", into "Media", one file at a time); `public.ts` gives `PublicVideo` and `useVideos(ids)`.

**E. media 0.2.1: the player** (§8, 6). `public.ts`'s `useVideo(video: PublicVideo | null, {onPlay?}) -> VideoControls`: `videoRef` and `stageRef` (callback refs), `props` for the `<video>` (`src`, `poster`, `preload="metadata"`, `playsInline`, `crossOrigin="anonymous"`, a hidden `<track kind="captions">`), `state` (`idle`, `loading`, `playing`, `paused`, `ended`, `failed`), `toggle`, `pause`, `position_ms`, `duration_ms`, `seek`, `seekProps` (audio-player's keys and words), `captions`, `captionsOn`, `toggleCaptions`, `cue: string | null` (the caption showing, its tags removed, for the site to draw over the picture), `muted`, `toggleMute`, `fullScreen`, `toggleFullScreen`. It takes turns as embeds' `VideoPlaylist` does: `onPlay` is called at each start, so the site's `useExclusive(() => controls.pause())` gives it `claim`, and the music, YouTube and an uploaded video each pause the rest.

**F. discography 0.1.6: a single from a file** (decision 0084; P1). `POST /api/discography/admin/singles`, `discography.release.manage`, multipart `file` (`BODY_LIMITS` 64 MB) → 201 `FullTrack`: a draft release of kind `single`, it and its one track titled from the file's name without its extension, holding the master through `upload_track`'s checks and errors, with `publish_when_ready`. When `process_track` finishes, a release with `publish_when_ready` is published at once and the flag cleared; if the stream file fails, it stays a draft, flagged as a failed upload is now. `refs.upload` gets "Upload a track" ("WAV, AIFF, FLAC, Ogg or MP3, up to 60 MB each. Each one goes into Music as a single, named after its file.", into "Music", several at once), whose `readiness` reads `GET /admin/tracks/{id}`: "A new single in Music. Making the stream file 64%: it's on the site once that's done."

**G. featured 0.2.0** (decision 0084; P1, P2 and C):
- **Players the site names** (§8, 4). `featured.public.Players(items: tuple[Player, ...])` is featured's `SITE_OPTIONS`; `Player {key, label, accepts: tuple[str, ...], shows_on: str, kinds: tuple[tuple[str, str], ...] = (), on_dashboard: bool = False}`, refusing a bad or repeated key, an empty `accepts`, or a label or place too long. Players' reads and saves make each named player's row that's missing (`INSERT … ON CONFLICT DO NOTHING`) and bring its `accepts`, `kinds` and `shows_on` from the code; `label` and `on_dashboard` are set only when the row is made, then stay the owner's. A row the code stops naming loses `shows_on` and can be removed again. The live read answers a named player with no row as empty, writing nothing. VM Website's three are its ask's: `spotlight` (tracks, on the Dashboard), `releases` (albums) and `videos` (YouTube links and Media's videos, kinds `music-video`, `rap-battle`, `poetry`).
- `AdminSlot.shows_on: str | None`; `AdminSlots.site_names: bool`. While the site names any: `POST /admin/slots` is 409 `featured.site_names_players`; a named player's `PATCH` of `accepts` or `kinds`, and its `DELETE`, are 409 `featured.site_named`. A site that names none keeps New player (§8, 4).
- **Players' page:** "Shows on [where]." with the home icon above each tab's intro; a named player's settings show "Shows on" and "Takes" as facts with the board's note; no New player, no key, no Remove.
- **Kinds on items:** `RefIn.kind` and `RefShown.kind` (`str | None`), checked against the slot's kinds as a link's is, so Media's videos carry `music-video`, `rap-battle` or `poetry`.
- **The picker** draws the `refs.upload` entries of the type it adds, for a person holding the entry's permission and `featured.placement.manage`: the button and hint at its top, a row per file ("40% of 12 MB. It's added to the list and to Music when it's in.", progress, Cancel), then the made thing added to the list (Added), its line from `readiness` until it answers null.
- `refs.py`'s `USES` (B).

## 3. Data

| Table | Column | Type | Null | Default / FK / index |
|---|---|---|---|---|
| `kernel_upload` (`kernel_0017_uploads.py`) | `id` | uuid | no | PK |
| | `module`, `key` | varchar(40), varchar(512) | no | `key` unique |
| | `content_type`, `size`, `public` | varchar(127), bigint, boolean | no | `size` > 0 |
| | `uploaded_by` | uuid | yes | FK `auth_user.id` ON DELETE SET NULL: the ticket stays until the prune deletes its file |
| | `created_at`, `expires_at` | timestamptz | no | index `expires_at` |
| `media_video` (`media_0002_videos.py`, which also grants `media.video.*` to admin and editor) | `id`, `version` | uuid, integer | no | PK; `version` ≥ 1 |
| | `key`, `content_type`, `bytes` | varchar(512), varchar(20), bigint | no | `key` unique; `content_type` in (`video/mp4`, `video/webm`) |
| | `duration_ms`, `width`, `height` | integer | no | each > 0 |
| | `filename`, `title` | varchar(150), varchar(200) | no | `title` 1 to 200 |
| | `poster_image_id` | uuid | yes | FK `media_image.id` ON DELETE RESTRICT, with its `media_use` row |
| | `frame_version` | integer | yes | the first frame's files, `media/videos/<id>/frame-<n>-<width>.webp` |
| | `captions_key`, `youtube_url`, `youtube_id` | varchar(512), varchar(500), char(11) | yes | the link and its id both or neither |
| | `uploaded_by` | uuid | yes | FK `auth_user.id` ON DELETE SET NULL |
| | `created_at`, `updated_at` | timestamptz | no | index `created_at` |
| `featured_slot` (`featured_0002_site_players.py`) | `shows_on` | varchar(120) | yes | set only for a player the site names |
| `featured_placement` (same) | `an_item_or_a_link` | check | — | `kind` allowed on an item too |
| `discography_release` (`discography_0003_singles.py`) | `publish_when_ready` | boolean | no | `false` |

A video's file is in the public bucket at `media/videos/<id>/<uuid>.<mp4|webm>`, its captions beside it as `text/vtt`. No row-level security: each route checks its permission.

## 4. Files, in seven PRs, each `module-contract-lint`ed

1. **The kernel's uploads** (A, 0080): `kernel/backend/kernel/uploads.py`, `storage.py`, `app.py` (the CSP), `__init__.py`, `kernel/migrations/0017_uploads.py`; SPEC 6, 10 and 15; decision 0054's status line; discography's contract and `MODULE.md`, whose non-goal stays for audio.
2. **Hook 11's uses and uploads** (B, 0081): `refs.py`, `modules.py`, `harness/registry.py`, `kernel/web/src/slots/types.ts`; `modules/_template`; SPEC 6, 7 (the hooks index) and 8; `module-contract-lint`'s row and `docs/SKILL-BACKLOG.md`.
3. **The site's options** (C, 0082): `app.py`, `modules.py`, `__init__.py`; `templates/site/backend/app/site/options.py`, `main.py`, `worker.py`; the harness; SPEC 4, 6 and 7.
4. **media 0.2.0** (D, 0083). 5. **discography 0.1.6** (F). 6. **featured 0.2.0** (G, 0084). 7. **media 0.2.1** (E).

PRs 1 to 3 touch the kernel files the side lane may also touch: it's told before each. VM Website gets each PR's number at its push and its landing.

## 5. Conventions this follows

`CLAUDE.md` (Rules, Two lanes); SPEC 6 to 8, 10 and 15; `dev plans/contracts/k3-storage.md`, `media.md`, `featured.md` (hook 11), `discography.md`, `audio-player.md` (`useExclusive`, `seekProps`); skills `mechframe-hook-designer`, `module-contract-lint`, `alembic-multi-module-migrations`, `verify-real-pass`.

## 6. Non-goals

- Transcoding, resizing or re-encoding video; live streams; an upload carried on after its page is closed or reloaded. (Uploads in parts were a non-goal here until 2026-12-22, when the kernel gained them: `uploads-in-parts.md`, decision 0115. Media takes them in 0.2.9; before it, a failed upload is sent again whole.)
- Audio straight to the bucket was a non-goal here until 2026-12-24, a master staying 60 MB through the app. No longer: discography 0.1.9 sends one in parts, up to 500 MB (`masters-in-parts.md`, decision 0117).
- Uploads by visitors or members.
- Replacing a video's file (delete and upload again); more than one captions file, or captions in another language than the site's.
- A video placed by any module but featured, or "Used in" for tracks and releases.
- Seeding or filling any player on staging.

## 7. Acceptance

- **Kernel:** `kernel/tests/test_uploads.py` against moto (its custom endpoint): begin, the PUT, finish; each refusal (too large, another's, expired, missing, a size, type or format that differs, the file deleted); cancel; the prune job; the CSP's `connect-src`. `test_refs.py`: `uses` from two fake modules, one pointing and one not. `test_site_options.py`: each refusal at the start, and the value read back. The web's slot test for `refs.upload`.
- **media:** contract tests for every route's access (anonymous 401, member 403, editor allowed), a ticket past 500 MB 413, bytes that aren't MP4 or WebM 422 with the file gone, a stale `version` 409, delete refused while featured places it and allowed after, captions that aren't WebVTT 422; Vitest for the codec check (fixture MP4s with `avc1` and `hev1`), the first frame, and `useVideo`'s controls, cue and turns.
- **discography:** a single from a file is a draft, published when its job finishes and not when it fails.
- **featured:** named players exist on a fresh database with no seed; an existing slot with the same key keeps its list; the refusals of B and G; a video from Media with a kind; the picker's upload rows (Vitest with a fake entry).
- **E2E** (`npm run e2e`, `moto[server]`'s ThreadedMotoServer as the bucket, a new dev dependency): Upload a video on AdminMedia and in Players' Add video, a stand-in MP4 straight to the bucket; Upload a track in Add track; the harness's `/featured.html` playing an uploaded video. axe clean.
- **Live:** once all seven land and VM Website takes them, the owner sets the CORS policy, uploads a video of about 400 MB and a track on staging; `/` and `/videos` play them; VM Website measures every state exact at 1440 and 390.

## 8. Open questions

1. **Decision 0054: uploads straight to the bucket for video?** *Recommended:* yes, `kernel.uploads` (A), for Media's videos only, with the CORS step at Cloudflare yours. A master stays 60 MB through the app, so discography's non-goal holds for audio. *The other way:* raise the route ceiling to 512 MB, which holds each 500 MB request open on the app and needs no CORS step.
2. **How featured's picker gets "Upload a track" and "Upload a video"?** *Recommended:* the web slot `refs.upload` (B): each module offers to make its type from a file, and the file goes to that module's own routes, so a video goes straight to the bucket and a track through discography's checks. *The other way:* `refs.Source.make(db, file)` on the server, every file through a featured route, which can't send a video straight to the bucket.
3. **"Used in" for a video on Players?** The ask has media list it, but featured doesn't require media. *Recommended:* hook 11's `USES` (B): featured answers where it places a thing, and media won't delete a video while it's placed. *The other way:* no "Used in" for videos, and a deleted video shows "Removed" on Players, as a deleted track does now.
4. **How the site names its players?** Decision 0073 turned this down as "a new kind of site file the kernel reads"; you've now asked for it. *Recommended:* `app/site/options.py`, given to `create_app` through hook 12 (C), which any module may take later; and a site that names none keeps New player. *Other ways:* featured's own `name_players(...)` call from `app/main.py`, with no kernel change; or a migration of the site's own, which needs a site Alembic branch and a migration for each change of place.
5. **What plays an uploaded video?** The ask has featured's live read carry the file, poster, captions and length. *Recommended:* featured gives the video as an item (type, id, title, kind), and the site reads media's `GET /api/media/videos?ids=` for what plays, as it reads discography's tracks for the Spotlight. *The other way:* a play payload in `refs.Ref`, which puts a video's shape in the kernel.
6. **Where the video player lives?** *Recommended:* media's web (`useVideo`, E), since every uploaded video is Media's. *Other ways:* a new `video-player` module, or audio-player.
7. **media requires embeds, for a video's YouTube link?** *Recommended:* yes, `embeds.public.recognise`, as featured does; embeds has no tables or settings. *The other way:* media reads YouTube's ids itself, a second copy of embeds' rule.

## Changes after approval

- **2026-12-25, the picker says the list still has to be saved (§2 G, the main lane; the owner's upload test on staging):** a song was uploaded from Players, its row said "Added" and "it's on the site once that's done", and the window was closed with the list unsaved, so the homepage had no Spotlight. featured 0.2.8 (#312) says at the window's top, under its Upload: "What you add isn't in the site's player until you press Done, then Save and go live." (VM Website's UP9: over Done, a long list put it out of view.) The row's own words stay the board's. The rest of the owner's test passed.

- **2026-12-24, a song of up to 500 MB (§2 F and §6, the main lane; the owner: "the audio has a 60mb limit"):** `POST /admin/singles` takes `{upload_id}`, not a file, and "Upload a track"'s hint says 500 MB. Its uploader tells the picker's row when the connection drops. A song over an hour is a single kept as a draft that says why. discography 0.1.9, `masters-in-parts.md`, decision 0117.

- **2026-12-24, how loud a video plays (§2 E, the main lane; the owner, on staging: the button "only mutes and re-enables and has no volume control"):** `VideoControls` gains `volume` (0 to 1, 0 while muted), `setVolume`, `volumeProps` (a slider's words and keys, `seekProps`' shape) and `canSetVolume`, false on an iPhone, whose Safari leaves it to the phone's buttons. The viewer's sound carries to a new `<video>` too, not only to the next video given to the same one. media 0.2.11; the bar is the site's to draw.

- **2026-12-23, the row when the connection drops (§2 B and G, the main lane; the owner: "Add them next"):** `RefUploader.upload` takes a last, optional `waiting?: (waiting: boolean) => void`, told true while something waits to be sent again and false once it moves (decision 0115, amended; §2 B's signature has it). The picker's row then says "Connection dropped. Trying again." in place of its percent line, its bar where it was and Cancel still there, as Media's own row does. The row keeps its height meanwhile (the owner, 2026-12-23, on VM Website's measure: it lost a line at 390). Accepted when: the words show on a real upload from Players whose second part is cut off, the row, its Cancel and Done stay where they were at 1440, 430, 390 and 360, and the video is then added. Kernel `0.1.0-dev.11`, media 0.2.10 and featured 0.2.5, which both require it; discography's "Upload a track", one request that isn't tried again, is unchanged. No migration.
- **2026-12-02, Replace for a video (§6, the main lane):** the non-goal "Replacing a video's file (delete and upload again)" is withdrawn: media 0.2.4 replaces a video's file in place under the same id, by `dev plans/contracts/video-replace.md` (VM Website's V1, approved as recommended). The rest of §6 stands.
- **2026-12-02, the e2e bucket (§7, the main lane):** the e2e server's bucket is moto's `ThreadedMotoServer`, as approved, but behind the site's own address, not at its own: the kernel's CSP allows a connect, an image and media only from an https origin or the page's own, and moto is plain http, so `harness.e2e`'s `BucketDoor` hands the two bucket paths (`/e2e-private/`, `/e2e-public/`) on to it, ranges included. A browser's PUT therefore never leaves the page's origin, and the bucket's own CORS policy, the owner's step at Cloudflare, is not exercised by the e2e run. The specs: media's upload of an image and of a video (a WebM recorded in the page) with its poster and file loaded and played; Players' Add video and Add track; the harness's `/featured.html` playing the uploaded video through `useVideo`. Each checks the CSP refused nothing and axe finds nothing. media 0.2.2 follows: axe found the Video tab's tiles not named by their visible words.
- **2026-12-02, media 0.2.1 (§2 E, the main lane):** §2 E's names are settled as built, the behaviour approved unchanged. `captions` is whether the video has captions at all (the site's cue to offer the button), `captionsOn` whether they are on, and `props` carries the hidden `<track kind="captions">` as its `children`, with no `srclang` since the site's language isn't known to media. `seekProps` is an object to spread, not a function. `toggleCaptions` on a video without captions does nothing, and the viewer's choice of captions and sound carries to the next video given to the same element. `duration_ms` is the file's own length once known, else the library's, and null with no video. The track stays `disabled` until the captions are switched on and then `hidden`, so a viewer who never turns them on never fetches the file; in a full screen of the video alone (no `stageRef` given, or an iPhone's) it is `showing`, as the site's cue isn't in that screen. Given `null` after a video, the hook pauses the element and lets its file go (`load()`), and ignores the element's events until the next video (CodeRabbit on #196). A site should destructure the controls: ESLint's `react-hooks/refs` rule reads `controls.videoRef` as a ref read in render.
- **2026-11-30, discography 0.1.6 (§2 F, the side lane):** a single's `publish_when_ready` is cleared by whoever publishes, schedules or unpublishes it before its stream file is made, so the job never undoes their choice. "Upload a track" sends each file by XMLHttpRequest for the picker's progress, and its `readiness` says "A new single in Music, kept as a draft." with the failure's words when the stream file fails. `FullTrack` carries its release's `release_status` and `publish_when_ready`, so the row drops "it's on the site once that's done" for a single someone scheduled or unpublished, and "kept as a draft" for one that isn't a draft (CodeRabbit on #187). §2 F names decision 0084, which is featured 0.2.1's: discography 0.1.6 settles nothing past this contract and decision 0081, so it has no record of its own.
- **2026-11-29, #183 (hook 12, the side lane):** every process the site starts takes `OPTIONS`, `app/seed.py` and `app/owner.py` too, as a job or a seed may read a module's options; `create_worker(options=)` beside `assemble`'s. The harness's own app, worker and seed take `harness/options.py`, and its test app `build_test_app(options=)` gives none unless a suite passes them, so a suite that makes its own players on Players still can.
- **2026-11-29, #178's second and third reviews (Codex):** `finish` leaves the ticket's own key alone, so a finish whose transaction rolls back can run again; `cancel` takes the copy such a finish left. Every ticket stays until its day is out, as a PUT may land long after it started. A ticket whose day runs out unspent loses its copy at the module's key too, and `begin` takes only a key that holds nothing.
- **2026-11-30, #186 (featured 0.2.0, CodeRabbit):** §2 G's reads that make the named players' rows were against SPEC 7's "Nothing changes state on GET", which neither this contract nor decision 0082 amended. Decision 0077 adds that one exception to SPEC 7: an admin read may make or bring up to date what the site's code names, idempotent, audited and decided by nothing in the request. The behaviour approved here is unchanged. Players also waits for its list to answer before it offers New player.
- **2026-11-29, the owner ("Fine with the side lane split, go ahead"):** featured's §2 G is two PRs. The side lane's featured 0.2.0 is the players the site names (P2, `featured_0002`), after its PR 3, the site's options (hook 12, decision 0082). The main lane's featured 0.2.1 is the picker's uploads, kinds on items and `USES` (`featured_0003`, decision 0084).
- **2026-11-29, #178's review (Codex):** a ticket's PUT lands on its own key, `<module>/uploads/<ticket id>`, not the module's. `finish` copies it to the module's key on the store's side (`storage.copy`) and checks the copy, so a link still in its 15 minutes can't send other bytes over the checked file. A spent ticket (`kernel_upload.finished_at`) stays until it expires, and the prune then deletes what its own key holds. Nothing changes for a module calling `begin`, `finish` and `cancel`.
