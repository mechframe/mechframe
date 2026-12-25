---
feature: Music takes a WAV of up to 500 MB, sent to the bucket in parts (discography 0.1.9)
status: approved
approved: 2026-12-24, the owner ("Build it"), as recommended
plan: the owner's test on staging, 2026-12-24 ("the audio has a 60mb limit and most good WAV files are between 60 and 100mb")
pr: 297
---

# Contract: a song's file in parts

## 1. Goal

A song's master of up to 500 MB goes into Music from an ordinary home connection, and a drop costs one 16 MB part, not the file. Today it's 60 MB at most, sent whole through the app.

**Why 60 isn't enough:** a stereo WAV at 24 bits and 48 kHz is 17.3 MB a minute, so 60 MB is under four minutes. At 96 kHz it's 34.6 MB a minute, under two. 500 MB is about 30 minutes at 48 kHz and 15 at 96.

**Why not only a bigger number:** the kernel caps a request through the app at 64 MB (decision 0054), and such an upload has no second try. Video had the same fault until decision 0115.

## 2. Interfaces

All under `discography.release.manage`, as the upload routes are now.

| Route | What |
| --- | --- |
| `POST /api/discography/admin/uploads` `{filename, size}` | A ticket, `MasterTicket`, as media's `VideoTicket`: 413 `discography.too_large` past 500 MB, 415 `discography.not_audio` for a name that isn't WAV, AIFF, FLAC, Ogg or MP3, 503 `discography.storage_off` |
| `POST /api/discography/admin/uploads/{upload_id}/parts` `{numbers}` | `{links: [{number, url}]}` |
| `DELETE /api/discography/admin/uploads/{upload_id}` | Given up, what landed gone |
| `POST …/releases/{id}/tracks/upload`, `POST …/singles`, `PUT …/tracks/{id}/audio` | **Changed:** each takes `{upload_id}` in place of the file, and answers what it does now |

- **When a file is judged:** its name and size before it's sent; its first bytes when it lands (415, the file gone, no track or release made); its length, sample rate and whether it reads to the end in the job, which already says each in words on the track.
- **What changes for the team:** a file that starts as audio but turns out broken, too long or at a rate the site can't use is now a track with the reason on it, or a single kept as a draft. Today it's refused before a track is made.
- **A track's title from the file's tags** is set by the job, while the title is still the one the file's name gave, by Try again too. A replaced file's tags name nothing, and a single keeps its file's name, as now. That name is the one the bucket keeps, 150 characters with its extension: a longer one gives a shorter title, to type over.
- **Web:** `uploadTrack`, `replaceAudio` and the `refs.upload` entry use the kernel's `sendFile`. "Upload a track" on Players also says "Connection dropped. Trying again." Music's own two pages gain the percent and the same words. The hints say 500 MB, and stop asking for FLAC.

## 3. Data

One column, by migration `discography_0004` (none was planned; added in #297's review, 2026-12-24): `discography_track.file_named`, nullable JSONB, the title and slug a file's name gave its new track. The job reads the tags against it and clears it; a job that fails leaves it, so Try again's does the same. A single and a replaced file have none. A master's key is `discography/masters/<id>/<random>.<ext>` in the private bucket, as now, the id a UUID made for each upload, not its ticket's. The kernel deletes every ticket a day after it was made, spent or not: an unspent one takes its file with it, and a spent one's master is the track's and stays.

## 4. Files

discography: `router.py`, `schemas.py`, `service.py`, `jobs.py`, `__init__.py` (its `BODY_LIMITS` go), `web/api.ts`, `web/singles.ts`, `web/module.web.ts`, `web/pages/AdminRelease.tsx`, `web/pages/AdminTracks.tsx`, `MODULE.md`, `CHANGELOG.md`, tests. Decision 0117, amending 0070's item 2 (60 MB). The generated files. No kernel change, but it needs the kernel's uploads in parts: `requires.kernel` is `^0.1.0-dev.11`.

## 5. Conventions this follows

Decisions 0080, 0081 and 0115; `uploads-in-parts.md`; media's `videos.py` and `videos.ts` as the pattern.

## 6. Non-goals

- Tracks over 60 minutes, M4A or ALAC. Letting visitors download the original.
- Any change at Cloudflare for a site with Downloads: the private bucket's CORS policy already allows what it sends in parts. A site with discography and no Downloads needs the same rule, PUT from the site's address, or the browser blocks each upload (decision 0080).

## 7. Acceptance

- **Failing first:** a WAV of 61 MB is refused today, and goes in after.
- **Contract tests:** each new route refuses anonymous (401) and members (403); another person's ticket is 404; a renamed M4A is 415 and leaves no file, track or release.
- **The job:** a 500 MB WAV becomes a stream file inside its 30 minutes, its memory measured.
- **End to end:** a WAV of over 16 MB, one part cut once, becomes a single that plays.
- **VM Website measures** Music's two pages with the percent. Measured 2026-12-24 at 64241969: the row's height held as a song finishes (UP1), the keyboard's place kept as Cancel goes (UP2) and a failed upload's reason in the note over the page (UP3) were added after it.
- **Live, the owner:** a WAV of 60 to 100 MB on staging, played on the site.
- **Leaving during an upload** (the owner's picks, 2026-12-24: "Ask first" for a closed tab, then "Carry on" for another page; discography 0.1.11 and media 0.2.13): new songs, new images and videos, and a new file for a track go on when another of the site's pages is opened, with a note there once they're up or have failed. The browser asks before the tab is closed or reloaded, on any page. What leaving does stop asks first, "A file is still going up": a video's replace in Media, and Players' uploads. One guard a page: the router asks one blocker, the last one drawn. A question that began with a file keeps its two buttons until it's answered (featured 0.2.7; VM Website's UP5).

## 8. For the owner

1. **How should bigger songs go in?** *Recommended:* in parts, up to 500 MB.
   - *In parts, 500 MB:* takes long and 96 kHz WAVs too, and survives a dropped line. The larger change, all in the Music module.
   - *Raise the number to about 120 MB, sent as now:* a small change, with a kernel change for its 64 MB cap. A drop still loses the whole file, and a 96 kHz song of over three and a half minutes still won't fit.
   - *Leave it at 60 MB:* no work. Export as FLAC, which keeps every bit at about half the size.
