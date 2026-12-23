---
feature: Replace for a video (VM Website's V1), with the length chip on the well (V6), in media 0.2.4
status: approved
approved: 2026-12-02, about 22:10 Eastern, as recommended ("Yes, as recommended": §8's four answers), relayed by VM Website Dev 39
plan: `dev plans/2026-12-02-next-session-m4v-step-5.md` §4, 2
pr: — (read from GitHub just before its push)
---

# Contract: Replace for a video

## 1. Goal

VM Website's V1 (`C:\DEV\VM Website\dev plans\2026-12-02-adminmedia-video-tab-parity.md`): the AdminMedia board's video panel has Copy link, **Replace** and Delete; media's has no Replace. Afterwards an editor replaces a video's file in place, as an image's Replace does: the same id, so every player that places it (featured's Videos, the homepage, `/videos`) plays the new file, with no delete and upload again. This reverses one non-goal of `video-and-players.md` (§6: "Replacing a video's file (delete and upload again)").

V6 rides along (VM Website Dev 39, 2026-12-02, on the owner's OK): a tile's length chip mixes the theme's well, not the canvas.

## 2. Interfaces

**HTTP** (`/api/media`, the video routes' `video-and-players.md` §2 D, unchanged but for these):

| Route | Access | What |
|---|---|---|
| `POST /admin/videos/{id}/uploads` | `media.video.manage` | `{filename, content_type, size}` → 201 `VideoTicket` whose file lands at `media/videos/<id>/replace-<uuid>.<mp4\|webm>`: under the video's own id, its name saying it's a replace's (0.2.9), so a new video's parts route, `POST /admin/videos/uploads/{upload_id}/parts`, and `POST /admin/videos` refuse its ticket (404 `kernel.upload_not_found`) whether or not the video is still there. 404 `media.video_not_found`; 413 `media.video_too_large`, 415 `media.not_video`, 503 `media.storage_off`, as an upload's |
| `PUT /admin/videos/{id}/file` | `media.video.manage`; multipart, `BODY_LIMITS` 5 MB | `upload_id`, `duration_ms`, `width`, `height` and the `frame` file → 200 `Video`, with `used_in`. 404 `media.video_not_found`; the ticket's refusals from `uploads.finish` (404 `kernel.upload_not_found`, 409 `kernel.upload_missing`); 422 `kernel.upload_mismatch` for bytes that aren't MP4 or WebM, or a ticket begun for another video or for a new one, the landed file deleted |
| `DELETE /admin/videos/{id}/uploads/{upload_id}` | `media.video.manage` | Cancel a replace's ticket: only the person's own, and only one begun for this video (404 `kernel.upload_not_found` otherwise). An upload's cancel, `DELETE /admin/videos/uploads/{id}`, is as it was: it takes any ticket of the person's own, a replace's included, and only gives the upload up |

No `version` on the replace, as an image's has none: two replaces at once, the later wins. A replace moves the video's `version` on, as any change does, so a title or link typed in another panel before it is refused on Save (409 `media.changed`), kept, and saved over it on the next Save, as after anyone's change; the panel that replaced carries its own draft to the new version only when the replace was the one change since: its draft was typed on the version the replace began from and the answer is one version on. Otherwise someone saved meanwhile, and the draft keeps its own version, so its Save meets their change (409 `media.changed`) as above.

**Python** (`modules/media/backend/media/videos.py`):
- `begin(db, *, filename, content_type, size, by, video_id: uuid.UUID | None = None) -> uploads.Ticket`: with `video_id`, the key is under that video's id, its name starting `replace-`, after `get(db, video_id)`.
- `replace(db, video_id, *, upload_id, duration_ms, width, height, frame_data, by) -> MediaVideo`: the frame checked first (`pictures.prepare_frame`), then `uploads.finish` with `looks_like`, then the row locked (`get(..., lock=True)`) and its key's id checked against `video_id`. It sets `key`, `content_type`, `byte_count`, `duration_ms`, `width`, `height`, `filename` (the ticket's, cleaned), `frame_version` (the next of `media_file_version_seq`, as an image's replace takes, so a rolled-back try can't share a later try's frame keys), `version + 1` and `updated_at`; it keeps `id`, `title`, `poster_image_id`, `captions_key`, `youtube_url`, `youtube_id`, `uploaded_by` and `created_at` (§8, 1 and 3). The new frame's files are deleted unless the transaction commits (`service.until_committed`); the landed video is the ticket's until then, so a finish that fails can be tried again, and the ticket's cancel or prune takes it (0.2.9). Audit `media.video.replaced`.
- **The old files** (the video's old key, its old frame and copies) go to a new job, `media.delete_files` (`@jobs.handler(DELETE_FILES, tries=5, timeout=300)`, payload `{"keys": [str]}`, discography's `delete_files` copied), enqueued in the replace's transaction with `run_at` one day on (§8, 2): a page already open plays the old file to its end, and a replace that rolls back enqueues nothing.

**Web** (`modules/media/web`):
- `components/videos.ts`: `replaceVideo(id: string, file: File, sent: (bytes: number) => void, signal: AbortSignal, finishing?: (finishing: boolean) => void, waiting?: (waiting: boolean) => void): Promise<Video>`, sharing `check` (type, 500 MB, plays, H.264 and AAC, first frame) and the kernel's `sendFile` with `uploadVideo`. Since 0.2.9 (decision 0115), `finishing` is told true when the finish is asked and false when parts the library never got are sent again, so Cancel is back meanwhile; `waiting` is told true while a dropped line is tried again; a refusal is a `VideoRefused` with `uploadVideo`'s words. The `api.ts` client's two routes from `schema.ts`.
- `pages/VideoTab.tsx`, the open video's panel: **Replace** between Copy link and Delete (the board's order), shown to `media.video.manage`, a hidden `<input type="file" accept={VIDEO_ACCEPT} aria-label="Replace the file">`. While it uploads, the preview's place holds the Video tab's upload row ("Replacing video-4.webm", the bar, "40% of 312 MB", Cancel except while `finishing` is true), the panel's other buttons disabled. Done: the toast "Replaced: every page that places it plays the new file." and the panel's facts read again (§8, 4); refused or failed: a danger toast with the problem's words, the video as it was. Unsaved edits in the panel stay, and save after it on the new `version` when the replace was the only change since they were typed (§2's paragraph on `version`).
- `media.css`: `.mf-media-length { background: color-mix(in srgb, var(--mf-color-well) 86%, transparent); }` (V6).

## 3. Data

None: no table, column or migration. `frame_version` takes values from the existing `media_file_version_seq`; `media.delete_files` is a job in the kernel's queue.

## 4. Files

One PR, media 0.2.4 (a patch: routes added, none changed): `backend/media/videos.py`, `router.py`, `__init__.py` (`BODY_LIMITS` gains `PUT /admin/videos/{video_id}/file` at 5 MB), a new `jobs.py` imported from it; `web/components/videos.ts`, `web/pages/VideoTab.tsx`, `web/media.css`, `web/api.ts`, `web/schema.ts`; `module.json`, `MODULE.md`, `CHANGELOG.md`; the regenerated OpenAPI spec, `catalog.json` and `docs/HOST-VARIABLES.md` (`docs/COMMANDS.md`); this contract, and `video-and-players.md`'s §6 under "Changes after approval". VM Website gets the number at the push and the landing.

## 5. Conventions this follows

`CLAUDE.md` (Rules, Two lanes); `dev plans/contracts/media.md` (the image's `PUT /admin/images/{id}/file`, `service.replace`) and `video-and-players.md` §2 A and D; discography's `delete_files` job; skills `module-contract-lint`, `verify-real-pass`; the board-parity e2e pattern (comments' `boards.spec.ts`).

## 6. Non-goals

- Transcoding or re-timing: the captions file is kept as it is, not checked against the new length.
- Earlier files kept for undo, or a list of a video's past files.
- A duplicate check: the server never reads the whole file, so the same file again is a replace like any other (an image's says `media.already_in_library`).
- Replace from featured's picker, Players or `refs.upload`; a replace of a YouTube link's video.
- "Replaced on [date] by [name]" on the panel (§8, 3).

## 7. Acceptance

- **Service** (`tests/backend/test_videos.py`, moto): a replace keeps the id, title, poster pick, captions and link, and sets the new key, measures, file name and a new frame; `version` goes up one; the old files stay until `media.delete_files` runs, enqueued a day on, and are gone after it; a rollback keeps the old files and deletes the new; a ticket begun for another video or for a new one is 422 with its file gone; bytes that aren't MP4 or WebM 422.
- **Contract** (`tests/contract/test_videos_contract.py`): each new route anonymous 401, member 403, editor allowed; `upload`-only refused all three; the replace's cancel taken by `manage` alone, and 404 on another video's path.
- **Vitest** (`tests/web/videos.test.tsx`): Replace shown to manage only; the row, its progress and Cancel; the refused file's words; unsaved edits kept and saved after; a title saved elsewhere during the replace leaves the draft on its own version.
- **E2E** (`tests/e2e/media.spec.ts`): an editor uploads a WebM recorded in the page, replaces it with another of a different size, and the panel reads the new size with the same id, title and captions, the new file loading from the bucket; the CSP refuses nothing, axe finds nothing. The tile's length chip measures the well at 86% over the tile (V6).
- **Live:** VM Website takes media 0.2.4 and measures the video panel's buttons and the chip against AdminMedia at 1440 and 390.

## 8. Open questions

1. **What carries over?** *Recommended:* the title, a poster picked from Images, the captions and the YouTube link all stay; the first frame is made again from the new file, so a video showing its first frame shows the new one. A replace is usually the same video exported again. *The other way:* the captions are cleared, since they're timed to the old file, and the video goes back on "No captions" until they're added again.
2. **The old file?** *Recommended:* kept a day, then deleted by the job `media.delete_files`, so anyone already playing it, or on a page loaded before the replace, sees it through. *The other way:* deleted once the replace commits, as an image's old file is; a page already open then fails to play until reloaded.
3. **"Added Nov 21, 2026 by Big Haas" after a replace?** *Recommended:* it stays the video's first upload, as an image's does after a replace; the replace is in the audit log (`media.video.replaced`, with who). *The other way:* the panel says "Replaced [date] by [name]", which needs two new columns (`media_0003`).
4. **Permission?** *Recommended:* `media.video.manage`, as an image's Replace takes `media.image.manage`: it changes a video every page plays. *The other way:* `media.video.upload`, like a new upload.

## Changes after approval

- **The replace's own cancel** (the build, 2026-12-02): §2 had a replace's ticket cancelled at the upload's route, answering to `media.video.upload` or `media.video.manage`. The kernel can mark a route with one permission, not either of two, so the replace has its own `DELETE /admin/videos/{id}/uploads/{upload_id}` (`media.video.manage`, the ticket's key under that video), and an upload's cancel keeps the access it had.
- **A replace and a draft's version** (CodeRabbit on #207): §2 said an open Save was refused only if someone saved a field in between, but a replace moves `version` on. It now says what happens: another panel's draft meets 409 `media.changed` once and saves over it on the next Save; the replacing panel's own draft is carried to the new version only when the replace was the one change since (its draft's version is the one the replace began from, and the answer one on); a save by someone else meanwhile leaves the draft on its own version, to meet that change (CodeRabbit's follow-up on the same thread).
