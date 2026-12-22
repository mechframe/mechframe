---
feature: big files go to the bucket in parts, each tried again when the line drops (kernel 0.1.0-dev.10, media 0.2.9, downloads 0.1.9)
status: approved
approved: 2026-12-22, the owner ("Build it now"), as recommended
plan: dev plans/2026-12-21-staging-cors-and-upload-steps.md (its Result has the evidence)
pr: —
---

# Contract: uploads in parts

## 1. Goal

A video of up to 500 MB, or a download of up to 2 GiB, gets to the bucket over an ordinary home connection. A drop or a stall costs one part of 16 MB, sent again by itself, not the whole file. The bar counts only what the bucket has confirmed, plus the parts on their way, so 100% means the bucket has the file.

**Why:** on staging (2026-12-22) a 72 MB video uploaded and a ~400 MB one didn't: its bar read 100% in about 10 seconds, then it failed some 20 minutes later. A file goes as one PUT today (decision 0080), which has no second try and no time limit when it stalls. Cloudflare's guide keeps one PUT for files under about 100 MB. Decision 0080 put parts off ("Not now"); this takes them up.

## 2. Interfaces

**`kernel.uploads`** (a ticket, its owner, its day and its holding key stay as decision 0080 has them):

- `PART_BYTES = 16 * 1024**2`. A file over it goes in parts, all that size but the last (R2 wants equal parts of 5 MiB or more). A file up to it stays one PUT.
- `begin(..., parts: bool = False)`: a module asks for parts; without it every file is one PUT, as before. `Ticket` gains `parts: Parts | None`, `Parts {size: int, count: int}`. With parts, `url` is None and `headers` is empty.
- `await part_links(db, ticket_id, *, module: str, by: uuid.UUID, numbers: list[int]) -> list[PartLink]`, `PartLink {number: int, url: str}`: 1 to 8 parts at a time, each link signed for that part's exact length and for `LINK_SECONDS`. It's asked for again on each retry, so a link never runs out on a slow line. 404 `kernel.upload_not_found` as `finish`; 422 `kernel.upload_part` for a number the ticket doesn't have.
- `finish(...)`: with parts, it reads the bucket's own list of them, joins them at the module's own key, and checks the file there as today. 409 `kernel.upload_missing` gains `missing: [numbers]`, so the browser sends only those. A finish rolled back after the join runs again.
- `cancel(...)` and `kernel.prune_uploads` also abort the unfinished parts, so none are left to pay for.

**`kernel.storage`:** `begin_parts`, `signed_part`, `list_parts`, `join_parts` and `drop_parts`, over S3's CreateMultipartUpload, UploadPart, ListParts, CompleteMultipartUpload and AbortMultipartUpload. R2 has all five.

**HTTP,** each `{numbers}` → `{links: [{number, url}]}`, under the permission of the ticket's own route:

| Route | Ticket |
| --- | --- |
| `POST /api/media/admin/videos/uploads/{upload_id}/parts` | a new video |
| `POST /api/media/admin/videos/{video_id}/uploads/{upload_id}/parts` | a video's replaced file |
| `POST /api/downloads/admin/files/uploads/{upload_id}/parts` | a download's file |

`VideoTicket` and `UploadTicket` gain `parts`, and their `url` may be null.

**Web, `@/kernel`:** `sendFile(ticket, file, { links, sent, waiting, signal, finish })`, for one PUT or parts, answering what `finish` does. It replaces media's `putFile` and downloads' copy of it. Three parts at once. A part whose line drops, that the bucket answers 408, 429, 5xx, or 403 (its link may have run out), or that is quiet for 30 seconds with the rest of the upload, or for 3 minutes alone, is stopped and sent again on a fresh link after 1, 2, 4, 8 and 16 seconds; `waiting(true)` meanwhile, and the row says "Connection dropped. Trying again." After five more tries it stops with today's words, and at once for any other refusal.

## 3. Data

`kernel_0023`, not destructive:

| Table | Column | Type | Null | Default |
| --- | --- | --- | --- | --- |
| `kernel_upload` | `parts_id` | `text` | yes | none (one PUT) |
| `kernel_upload` | `part_size` | `integer` | yes | none; set exactly when `parts_id` is (a check) |

## 4. Files

- Kernel: `backend/kernel/uploads.py`, `storage.py`, `models.py`, `migrations/0023_upload_parts.py`, `web/src/uploads/`, and their tests.
- media: `router.py`, `schemas.py`, `videos.py`, `web/components/videos.ts`, `web/pages/VideoTab.tsx`. downloads: `router.py`, `schemas.py`, `service.py`, `web/upload.ts` (goes), `web/pages/AdminDownloads.tsx`.
- Decision 0115 (amends 0080), SPEC 6, 10, 14.11 and 15, the generated files, both `MODULE.md`s and `CHANGELOG.md`s.
- Two PRs: the kernel, then media with downloads.

## 5. Conventions this follows

Decisions 0080 (tickets), 0102 (the kernel's build) and 0105; `video-and-players.md` §2 A, whose §6 non-goal on multipart uploads this ends; media's tests for `uploads` as the pattern.

## 6. Non-goals

- Carrying on after the page is closed or reloaded: the file is chosen again.
- Raising the 500 MB or 2 GiB limits; transcoding.
- Any change at Cloudflare: both buckets' policies already allow what this sends.

## 7. Acceptance

- **Failing first (Vitest):** a part cut off mid-send, and one that stalls for 30 seconds, each finish on the second try. Today both lose the file.
- **Kernel (pytest, moto):** a joined file has its size, type and download header; a missing part is 409 with its number; a short part is refused; another person's or module's ticket is 404; cancel and prune leave no parts; a rolled-back finish runs again.
- **Contract tests:** each new route refuses anonymous (401) and members (403).
- **End to end:** a file of over 16 MB, one part cut once, becomes a video that plays.
- **Live, the owner:** the same ~400 MB video on staging gets its poster, and plays.

## 8. Answered

1. **Send big files in parts?** Yes, now, before Stripe's test (the owner, 2026-12-22), as recommended.
   - *Parts:* survives drops, stalls and slow lines, and the bar is honest; one owner step (the live check). It's the larger change: a kernel build, a migration and two modules.
   - *A longer link only (an hour):* a few lines. It helps only if the 15-minute link is the cause, which nothing shows, and a drop still loses everything.
   - *Leave it, and keep videos under about 100 MB:* no work. The 500 MB limit then promises what a home connection may not do, and downloads (to 2 GiB) have the same weakness.

## Changes after approval

- **2026-12-22, parts are asked for:** `begin(..., parts=True)`. A site may take the new kernel before its modules, and a module from before answers a ticket's `url`, which a file in parts doesn't have.
- **2026-12-22, no copy:** the parts are joined at the module's own key, not at the holding key and then copied. No part's link works once they're joined, which is what the holding key was for, and copying a file of up to 2 GB again is time and space for nothing.
- **2026-12-22, `sendFile` takes the module's `finish`,** so it can send the parts a finish says never came, and waits while the computer is offline without using up its tries.
