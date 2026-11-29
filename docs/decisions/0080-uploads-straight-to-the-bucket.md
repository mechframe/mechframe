# 0080: Uploads straight to the bucket, for files too big to pass through the app

- **Date:** 2026-11-29
- **Status:** Decided. The owner approved `dev plans/contracts/video-and-players.md` on 2026-11-29 as recommended ("Approve as recommended", its seven answers), the first of which is this one. It amends decision 0054, which turned this way down on 2026-11-21. Applied with its own PR, before media 0.2.0 (decision 0083) takes it for videos.
- **Context:**
  - VM Website's ask C (`C:\DEV\VM Website\dev plans\2026-11-28-ask-c-uploaded-video.md`): staff upload MP4 and WebM videos of up to 500 MB into Media, played as uploaded (VM Website's `contracts/player-sources.md` §8, 6, approved 2026-11-27).
  - Decision 0054 lets a module's route take up to 64 MB (`MAX_ROUTE_BODY_BYTES`), read into memory. A 500 MB request through the app would hold the app's memory and a connection for as long as the upload takes, on a phone's upload speed, many minutes.
  - Decision 0054 rejected a signed upload as "more moving parts", since media's images are re-encoded and the app needs their bytes anyway. A video isn't re-encoded (no transcoding, the owner's choice), so the app never needs its bytes.
- **Decision:**
  1. **`kernel.uploads` keeps tickets:** `begin` signs one PUT of one file, for one key in one bucket, for one person of one module, whose signature fixes its `Content-Type`, `Content-Length` and `Content-Disposition: attachment`. The browser has 15 minutes to start it (`LINK_SECONDS`); the ticket holds for a day (`TICKET_HOURS`). A file is at most 2 GiB (`MAX_DIRECT_BYTES`) and STORAGE_MAX_BYTES, and the module names its own limit.
  2. **The PUT lands on the ticket's own key,** `<module>/uploads/<ticket id>` (`holding_key`), never the module's. A signed link can't be taken back, so it works until it runs out, finished or not: what it sends after the check must never reach the file the module serves (Codex on #178).
  3. **`finish` copies what landed to the module's key and checks the copy:** the copy is made on the store's side, and is what the PUT had sent when it was made. Its size and type are checked against the ticket's, and its first 4 KB against the module's `looks_like`; anything else deletes both copies and answers 422 `kernel.upload_mismatch`. A ticket that's another person's, another module's, spent or expired is 404 `kernel.upload_not_found`; one with nothing landed yet is 409 `kernel.upload_missing`, and holds. A finished ticket is spent (`finished_at`) in the module's transaction, and the key is the module's from then on. `finish` leaves the ticket's own key alone, so a finish whose transaction rolls back can run again (Codex on #178).
  4. **`cancel`** deletes what landed and spends the ticket. **`kernel.prune_uploads`**, hourly, deletes a ticket and what its own key holds once its link can't be used: a spent ticket once its 15 minutes are out, any ticket once its day is. A ticket whose day runs out unspent never had a finish that committed, so a copy at the module's key, from a finish rolled back, goes with it; `begin` takes only a key that holds nothing, so that copy is never a file the module keeps. The prune waits while storage is off.
  5. **No kernel route:** each module answers through its own routes and permissions, and its keys start with its id.
  6. **A file uploaded this way is always a download** (SPEC 15), even an image's type, since nobody checked its bytes before it was stored. `<video>` and `<track>` still play it.
  7. **The CSP's `connect-src`** gains STORAGE_ENDPOINT_URL's origin while storage is set, for the browser's PUT.
  8. **The bucket's CORS** is the owner's step at the provider: PUT, GET and HEAD from the site's own address, with the headers `content-type` and `content-disposition` (the contract §2 A has the policy).
- **Alternatives:**
  - Raising the route ceiling to 512 MB for one route (decision 0054's way). Rejected: each 500 MB request is held open on the app, and its bytes pass through memory for nothing.
  - A signed POST with a size range in its policy. Rejected: Cloudflare R2 doesn't take S3's POST uploads.
  - No tickets: a token in the link, and a prune that lists a pending prefix. Rejected: a ticket says whose and whose module's a file is, and keeps a spent link's key for the prune.
  - The PUT straight to the module's key, as first built. Rejected (Codex on #178): a link still in its 15 minutes after `finish` could send other bytes of the same length and type over the checked file. A checksum signed into the link was the other fix, but a browser would have to read a 500 MB file through twice.
  - Resumable (multipart) uploads. Not now: one PUT of up to 5 GiB is what R2 takes, and a 500 MB upload that fails is sent again.
- **Consequences:**
  - The kernel gains `kernel.uploads` (SPEC 6), `storage.signed_put`, `storage.head`, `storage.peek` and `storage.copy`, the table `kernel_upload` (`kernel_0017`, SPEC 14.11), and the job `kernel.prune_uploads`.
  - discography's non-goal ("Uploads over 64 MB, and uploads straight to the bucket") holds for audio: a master stays 60 MB through the app (the contract §6).
  - A site that uploads this way needs the bucket's CORS set before the first upload; without it the browser's PUT fails and nothing lands.
- **See:** `dev plans/contracts/video-and-players.md` §2 A, §3 and §8, 1; `kernel/backend/kernel/uploads.py`; decisions 0032, 0054 and 0083.
