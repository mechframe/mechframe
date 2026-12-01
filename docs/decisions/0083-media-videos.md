# 0083: media 0.2.0's videos, uploaded straight to the bucket with a poster, captions and a YouTube link

- **Date:** 2026-11-30
- **Status:** Decided. The owner approved `dev plans/contracts/video-and-players.md` on 2026-11-29 as recommended ("Approve as recommended", its seven answers), whose §2 D is this one; its fifth and seventh answers say what plays a video and that media requires embeds. Applied with media 0.2.0.
- **Context:**
  - VM Website's ask C: staff upload an MP4 or WebM of up to 500 MB into Media's new Video tab, with a title, a poster, captions and an optional YouTube link; Players' Videos tab picks it; the homepage and `/videos` play it in the site's own player when it has no YouTube link.
  - Decision 0080 sends a file that big from the browser straight to the bucket through `kernel.uploads`, and decision 0081 lets featured say where it places a video and lets media offer "Upload a video" in featured's picker.
- **Decision:**
  1. **`media_video`** (`media_0002`), granting `media.video.upload` and `media.video.manage` to admin and editor: one row per video, its file in the public bucket at `media/videos/<id>/<uuid>.<mp4|webm>`, its first frame beside it, its captions as `text/vtt`. No replacing a video's file: delete it and upload again.
  2. **The routes** of the contract's §2 D under `/api/media`: a ticket (413 `media.video_too_large` past 500 MB, 415 `media.not_video` for a type that isn't `video/mp4` or `video/webm`) and its cancel; the video made from a finished ticket with what the browser read of it and its first frame, the bytes starting as MP4 (`ftyp`) or WebM (EBML) or 422 `kernel.upload_mismatch` with the file gone; the list (with `no_captions`), one video with `used_in` from `kernel.refs.uses`, a change (409 `media.changed`, 422 `media.not_youtube`), captions (422 `media.not_webvtt`), a delete held while placed (409 `media.in_use` naming the places); and the public read by ids, at most 50, cached a minute.
  3. **The first frame** is the video's own poster: checked as an image upload is (`pictures.prepare`, refused as one is), then kept as WebP at the video's own shape, at most 1920 wide and 2400 high, with its smaller copies, never listed in Images. Its size is worked out from the video's width and height, so nothing about it is stored but `frame_version`. A browser that draws a canvas to PNG when asked for WebP (Safari) still gets a WebP kept.
  4. **A poster from Images** is a use of that image (`media_use`, owner `media.video:<id>`), so the image can't go while the video shows it; "Use the first frame" releases it.
  5. **The file's name** comes back from the store: the ticket signs it into the file's `Content-Disposition`, `storage.head` reads it back (`StoredFile.filename`) and `uploads.finish` hands it on (`Landed.filename`). No route carries it twice, and what's shown is what the download says.
  6. **In the browser**, before a byte is sent: the type, the 500 MB limit (the board's alert), an MP4's codecs read from its `moov` box wherever it sits (video `avc1` or `avc3`, sound `mp4a`, or a sentence saying to export H.264 and AAC), the file measured in a `<video>` (refused if this browser can't play it), its first frame drawn at most 1920 wide to a WebP. Then the PUT with its progress and Cancel, which gives the ticket up.
  7. **Hook 11:** `refs.py`'s `media.video` ("Videos"), always live, its picture the poster's smallest copy, its line "Uploaded, 3:12, with captions", "Uploaded, 3:12, no captions yet" or "Uploaded, 3:12, and its YouTube link"; the web's `refs.upload` entry "Upload a video", one file at a time, its refusals an `ApiProblem` for the picker's row. `public.ts` gives `PublicVideo` and `useVideos(ids)`.
- **Alternatives:**
  - The file's name as one more field of `POST /admin/videos`. Not taken: the ticket already signed it, and a second copy could differ from the download's.
  - The frame's size in columns of its own. Not taken: it follows from the video's width and height, which the row holds.
  - Replace on a video, as the board draws it. Not taken: the contract's non-goal (delete and upload again).
- **Consequences:**
  - SPEC 6's uploads row says what `finish` answers, `Landed {key, size, content_type, public, filename}`.
  - SPEC 15's third-party hosts: a module may give `media-src` `blob:`, which the browser needs to measure a picked file in a `<video>`; media's `CSP` does, so the site's policy has it only while media is on (Codex on #188). The panel's preview plays with `crossOrigin="anonymous"`, so captions at the bucket's own address load once its CORS is set.
  - media requires `embeds ^0.1` for a YouTube link's id (`embeds.public.recognise`), as featured does.
  - A 0.x caret stops at the next minor, so the modules that require media take `>=0.1.4 <0.3` (discography `>=0.1 <0.3`) in a patch each: blog 0.1.10, discography 0.1.7, portfolio 0.1.1 and roster 0.1.3. They use nothing of media's that changed. Every recipe with media gains embeds, or `mechframe new --recipe` refuses it.
  - `/admin/media?tab=video` is the Video tab; `?tab=video&video=<id>` opens one, the link of its poster's use.
  - The bucket's CORS (decision 0080) is the owner's step before the first real upload.
- **See:** `dev plans/contracts/video-and-players.md` §2 D, §3 and §7; decisions 0054, 0080, 0081 and 0084.
