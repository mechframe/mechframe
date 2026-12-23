# 0115: A big file goes to the bucket in parts, and what drops is sent again

- **Date:** 2026-12-22
- **Status:** Decided; applied with its PRs. Amended 2026-12-23 (item 8: a picker's row is told too). The owner chose it ("Build it now") over a longer link and over leaving it, as recommended. The contract is `dev plans/contracts/uploads-in-parts.md`. It amends decision 0080, which had put parts off, and decision 0081 (by item 8).
- **Context:**
  - Decision 0080 sends any file in one signed PUT, "and a 500 MB upload that fails is sent again".
  - On staging (2026-12-22) a 72 MB video uploaded. One of about 400 MB didn't: the page's bar read 100% within about 10 seconds, and some 20 minutes later the browser said only that the request had failed. What ended it isn't proved. Long sends from the same PC stalled that day too (`dev plans/2026-12-21-staging-cors-and-upload-steps.md`, its Result).
  - One PUT has no second try. A browser sets no limit on one that stops moving, and its progress counts what it has handed over, not what the bucket has.
  - Cloudflare's guide keeps one PUT for files under about 100 MB, and says a file in parts needs only its failed parts sent again.
- **Decision:**
  1. **`uploads.begin(..., parts=True)`** sends a file over 16 MB (`PART_BYTES`) in parts of that size, the last what's left. The ticket then has `parts {size, count}` and no `url`. A module that doesn't ask gets one PUT for any size, as before, so a site may take the new kernel before its modules.
  2. **`uploads.part_links`** signs 1 to 8 parts at a time, each for its exact length and for 15 minutes (`LINK_SECONDS`), under the ticket's own rules. The browser asks as it sends each part, and again on each try, so no link has to outlive a slow line.
  3. **The parts are joined at the module's own key,** by `finish`, with no copy. Decision 0080's holding key is there because a signed PUT can't be taken back; a part's link leads nowhere once the parts are joined, and nothing is at the key until then. The checks after it are the same, and so is a mismatch's end. A file in one PUT still lands on the holding key and is copied.
  4. **`finish` reads the bucket's own list of parts,** so the browser reports nothing. One that isn't there, or isn't its length, is 409 `kernel.upload_missing` with its number in `missing`. Parts the bucket cleared by its own rule are 404 `kernel.upload_not_found`. A join whose answer was lost, or whose transaction rolled back, isn't made twice.
  5. **`cancel` and `kernel.prune_uploads` drop the parts nobody joined.** R2 clears any left after seven days by its default rule.
  6. **The web kernel's `sendFile`** sends both kinds, and takes the place of each module's own PUT. Three parts at once. A try is stopped once the whole upload has been quiet for 30 seconds, or it alone for 3 minutes: a slow line may send the parts one by one, or still hold bytes the browser counts as sent. What drops, or is answered 408, 429 or 5xx, is sent again after 1, 2, 4, 8 and 16 seconds, then the upload stops. A part the bucket answers 403 is sent again too, on a fresh link, since its old one may have run out; any other refusal stops the upload at once, and so does a 403 to a file in one PUT, whose link stays the same. While the computer is offline it waits instead. `sent` reaches the file's size only once the bucket has all of it.
  7. **The kernel is `0.1.0-dev.10`,** with the migration `kernel_0023`: `kernel_upload.parts_id` and `part_size`, both null for one PUT. K2's API keys, which held that number, take the next free one.
  8. *Amended 2026-12-23 (VM Website's note on #292, the owner: "Add them next"):* **a `RefUploader`'s `upload` takes a last, optional `waiting`** (decision 0081's `refs.upload`), told as `sendFile` tells it, so a file added from another module's picker says "Connection dropped. Trying again." too. It's optional both ways: a picker that gives none and an uploader that ignores it work as before. media 0.2.10 tells it and featured 0.2.5 draws it. The kernel is `0.1.0-dev.11`, with no migration, and both require it: neither compiles on an older one's `RefUploader`.
- **Alternatives:**
  - **A longer link** (an hour). Not taken (the owner): it helps only if the 15-minute link was the cause, which nothing shows, and a dropped line still loses the whole file.
  - **Leaving it, and keeping videos under about 100 MB.** Not taken (the owner): Media says 500 MB, and downloads says 2 GB.
  - **Every part's link in the ticket.** Rejected: a slow line outlives them, and 2 GB is 128 links.
  - **The browser reporting each part's ETag.** Rejected: the bucket's own list is the truth, and the bucket's CORS need not show the header.
  - **Parts for every module at once,** without `parts=True`. Rejected: a module from before would answer a ticket with no `url`, and fail on every big file.
  - **Carrying on after the page is reloaded.** Not now: the browser would have to be given the file again.
- **Consequences:**
  - A site's bucket policy stays as decision 0080 has it: PUT from the site's address.
  - A finished file in parts is kept once, not twice for a day.
  - media and downloads take parts in their own PR, and need this build.
- **See:** `dev plans/contracts/uploads-in-parts.md`; `kernel/backend/kernel/uploads.py`; `kernel/web/src/uploads/send.ts`; decisions 0080, 0102 and 0105.
