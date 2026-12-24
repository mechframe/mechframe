# The buckets' CORS on staging, then the upload test: the owner's steps (M5h)

Written 2026-12-21 for the owner (step 2b's Live, `dev plans/contracts/video-and-players.md` §7; decision 0080).
You set each policy at Cloudflare; the agent never signs in there. No key is typed anywhere in these steps.

## Why

An upload goes from the browser straight to the bucket (a signed PUT), not through the site. Without a CORS policy
naming the site's address, the browser blocks that PUT and nothing lands. The video player also loads its file and
captions from the public bucket with `crossOrigin`, so that bucket needs GET and HEAD too, or a video doesn't play.

Staging's storage is set (checked 2026-12-21 from its pages' CSP): the R2 endpoint is in `connect-src`, and the public
bucket is served at its `pub-….r2.dev` address in `media-src`. The site uses two buckets, and **both need a policy**:

| Bucket | Which one at Cloudflare | Used by |
| --- | --- | --- |
| Public | The one whose **Public Development URL** (`pub-….r2.dev`) is on | Media's videos and images, tracks' stream files |
| Private | The other one: no public address | Downloads' files (Marketplace), track masters |

The contract named only the public bucket; Downloads (#221) came later and uploads to the private one, so its
`MODULE.md` now says so too.

## 1. The public bucket

Cloudflare dashboard → **R2 object storage** → **Overview** → the public bucket → **Settings** → **CORS Policy** →
**Add CORS policy** → the **JSON** tab → select everything already in the box (Cloudflare's `localhost:3000`
sample may be there) and paste over it, then save:

```json
[
  {
    "AllowedOrigins": ["https://vybesite.com"],
    "AllowedMethods": ["PUT", "GET", "HEAD"],
    "AllowedHeaders": ["content-type", "content-disposition"],
    "ExposeHeaders": ["ETag"],
    "MaxAgeSeconds": 3600
  }
]
```

## 2. The private bucket

The same place on the other bucket, with this one (PUT only: a download is the browser going to a signed link,
which needs no CORS):

```json
[
  {
    "AllowedOrigins": ["https://vybesite.com"],
    "AllowedMethods": ["PUT"],
    "AllowedHeaders": ["content-type", "content-disposition"],
    "ExposeHeaders": ["ETag"],
    "MaxAgeSeconds": 3600
  }
]
```

Exactly `https://vybesite.com`: no trailing slash, no path, no `www.` (it redirects). A launch on another domain adds
that address to both lists. Tell the agent when both are saved.

## 3. The upload test (signed in as the owner on https://vybesite.com/admin)

1. **Media → the Video tab → Upload** (`/admin/media?tab=video`; on the Images tab the same button opens a picker
   for PNG, JPEG and WebP only, which caught the owner on 2026-12-22): an MP4 (H.264 video, AAC sound) or a WebM,
   under 100 MB until staging has media 0.2.9, which sends a big file in parts (decision 0115); then one of about
   400 MB (500 MB at most).
   Watch the progress bar finish and the video appear with its poster. If it stops with "The bucket didn't take the
   file", the policy isn't right yet: tell the agent.
2. **Players → Videos → Add video:** pick that video. **Players → Spotlight → Add track → Upload a track:** a
   song file (this one goes through the site, not straight to the bucket).
3. Open `/` and `/videos` as a visitor: the video and the track play, on a computer and on your iPhone in Safari
   (the check waiting since 2026-11-28).
4. **Marketplace → Downloads:** upload a small file (a PDF will do): this proves the private bucket's policy.
   Delete it afterwards if you like (it can be deleted while no product delivers it).

Menu names are VM Website's and may read slightly differently. Then the agent checks the public bucket answers the
site's address (a request with `Origin: https://vybesite.com` gets `Access-Control-Allow-Origin` back), and
VM Website measures the pages at 1440 and 390.

## A note for the launch, not now

Cloudflare says an `r2.dev` address is rate-limited and meant for development. Before launch the public bucket wants
a custom domain (for example `media.vybesite.com`), then `STORAGE_PUBLIC_URL` set to it: the owner's call, with
VM Website.

## Result

- **Before** (2026-12-21): a preflight to the public bucket's `pub-….r2.dev` address with `Origin:
  https://vybesite.com` got `403 Forbidden` and no `Access-Control-*` header: no policy yet.
- **Both policies saved** by the owner ("Both saved", 2026-12-21). The same preflight to `pub-….r2.dev`, for GET and
  for PUT, still got `403` with no `Access-Control-*` header, 30 seconds on as well (Cloudflare's longest
  propagation); a plain GET there answers `404` for a missing key, so the address is up. Cloudflare's CORS page
  doesn't say whether `r2.dev` answers a preflight (it names custom domains and presigned URLs), and no page on
  staging links an object in the public bucket yet, so the probe settles nothing: the browser's own upload (a PUT to
  the S3 endpoint, a presigned URL) and the video playing (GET with `crossOrigin` from `r2.dev`) are the proof. The
  agent can't probe the S3 endpoint: the buckets' names are only in staging's variables, which it never lists.
- **First video upload failed at once** (2026-12-22): "The upload stopped before it finished. Check the connection
  and try again." That's `putFile`'s `onerror` (`modules/media/web/components/videos.ts`): the browser blocked the PUT
  before it got an answer, which a refused CORS preflight or a CSP block does, not a slow line (a refusal by the
  bucket reads "The bucket didn't take the file"). Read the same day: staging's `connect-src` has the R2 endpoint,
  and the kernel signs path-style links to that same host (`kernel.storage._client`), sending only `Content-Type` and
  `Content-Disposition`, both in the policy's `AllowedHeaders`. So the public bucket's policy is the suspect; the
  browser console's line says which.
- **The console's line** (the owner, 2026-12-22): "blocked by CORS policy: Response to preflight request doesn't pass
  access control check: No 'Access-Control-Allow-Origin' header is present". The PUT went to the public bucket
  (`kernel.uploads` holds a file at `media/uploads/<ticket>` in the bucket its ticket names, here `public=True`),
  path-style on the R2 endpoint. The agent sent the same preflight (OPTIONS, `Origin: https://vybesite.com`, PUT,
  `content-disposition,content-type`) to that address: `403`, no `Access-Control-*` header. So no rule is in force on
  the public bucket: the policy is on the other bucket, or wasn't saved. The agent re-sends that preflight after
  each change; a pass is `200` with `Access-Control-Allow-Origin: https://vybesite.com`.
- **The cause** (2026-12-22): the public bucket's CORS Policy held Cloudflare's sample (`http://localhost:3000`, GET
  only), word for word the one on Cloudflare's CORS page, so "Both saved" hadn't put ours there. The owner replaced
  it with step 1's policy, and the other bucket's sample with step 2's ("saved"). The agent's preflights then: the S3
  endpoint, PUT with both headers, `204` with `Access-Control-Allow-Origin: https://vybesite.com` and
  `Access-Control-Allow-Methods: PUT, GET, HEAD`; `r2.dev`, GET, the same (so `r2.dev` does answer CORS, which
  settles the question above); another origin, `403`. The private bucket's name isn't known here, so Downloads'
  upload is its proof. **For the steps:** say to replace whatever the box holds, sample and all.
- **The next try** (2026-12-22): the bar reached 100%, then no poster and Cancel still showing. Cancel turns to
  "Finishing…" only once `putFile` resolves (`VideoTab.tsx`'s `UploadRow`, `videos.ts`'s `send`), so the browser had
  sent every byte but had no answer from the bucket yet: not the site's step that makes the video (`POST
  /api/media/admin/videos`), which starts only after it. A refusal would have shown a message (`onload` non-2xx or
  `onerror`). Asked the owner for the PUT's row in the Network tab (its status and time).
- **It failed about 20 minutes after 100%** (the owner, 2026-12-22): "The upload stopped before it finished", and the
  row went (the page's catch cancels the ticket, which deletes what landed, so nothing is left to look at). That's
  `onerror` again: the connection dropped, or the bucket answered with an error that carries no CORS header (R2's
  403 for an expired link carries none, per its CORS page), which a browser reports the same way. Facts that bear on
  it: the link is signed for 15 minutes (`kernel.uploads.LINK_SECONDS`) and the file goes as one PUT of up to
  500 MB (decision 0080); Cloudflare's upload guide advises one PUT for files under about 100 MB and multipart above
  (the single-PUT limit is 4.995 GiB); one report has a browser's bar at 100% with only part of the file in R2. Not
  yet known which: the agent asked the owner for (a) how long the bar took to reach 100%, (b) the console's line
  for this failure, (c) whether a small video (about 30 MB) goes through. No code changes until one of those
  points at the cause.
- **What the owner saw next** (2026-12-22): that file's bar reached 100% in about 10 seconds, "far faster than I think
  it should have taken", and a 72 MB video uploaded and worked. So the policy, the link, the ticket and the finish all
  work; the size, or the time it takes, is what fails.
- **Measured from this PC the same day,** with blank data to Cloudflare's speed test (not to the bucket):
  - It sends 4.6 to 6 MB/s at its best, so ~400 MB needs over a minute. Its Wi-Fi link is 144 Mbps, 18 MB/s at most, so
    400 MB in 10 seconds can't have left it: the bar was wrong, if the upload was from this PC.
  - Long sends don't always get through: one of two 50 MB sends stalled at 6.8 MB and got a 502 after 33 seconds, and
    an 80 MB one hadn't finished at 30 seconds. Other traffic on the PC may have played a part.
  - The bar is honest for smaller files: 60 MB in the owner's Chrome took 10.1 seconds and matched the bytes leaving
    over Wi-Fi. The certificates were the sites' own, so nothing on the way was reading or holding the upload.
  - Cutting, stalling or refusing a 60 MB upload partway (a local server, headless Chromium) left the bar where it
    was, near 18%, so the early 100% isn't reproduced. The page's own percentage is right (`VideoTab.tsx`).
- **Not proved:** what ended the 400 MB one. Against the 15-minute link: `LINK_SECONDS` is the time to start a PUT, and
  AWS says a transfer begun in time carries on (R2's docs don't say). For the line: the stalls above. Either way one PUT
  has no second try and nothing notices a stall, and Cloudflare's guide keeps it for files under about 100 MB.
- **The fix:** `contracts/uploads-in-parts.md`, approved by the owner ("Build it now"). Until it's on staging, videos
  under about 100 MB.
- **Staging's own request log for those tries** (from VM Website, 2026-12-22, UTC; each stamp is a request's end): tickets at 15:42:29.974 and
  15:42:57.693, each cancelled within half a second (the CORS refusals); tickets at 15:50:35.216 and 16:01:35.465 with no
  finish and no cancel, the page loaded again at 16:01:15 and 16:26:10; the 72 MB video's ticket at 17:58:30.386 and its
  finish at 17:58:54.283, after 7.27 seconds of its own, so its PUT took about 16.6 seconds, near 4.3 MB/s; a download's ticket at 19:01:24.140 and its file's
  `POST /admin/files` at 19:01:25.491, `201`: the private bucket takes uploads too, so step 4 is done.
- **Big files go in parts now** (decision 0115, #291 and #292, on staging since 2026-12-23, 4:43 PM Eastern): 16 MiB at
  a time (the last part is what's left), each sent again if it drops.
- **It works** (the owner, 2026-12-23, about 6:40 PM Eastern, after being told staging was ready for the ~400 MB video:
  "Just a heads up, the video upload now works"). From the same log, UTC: the ticket at 23:35:02.117; 20 calls to
  `/parts`, all `200`, from 23:35:02.204 to 23:38:22.529; one finish, `201`, at 23:39:03.362. The whole took 4 minutes 2
  seconds.
- **Its size isn't known, but it wasn't 400 MB:** each try asks for one part's link, a part sent again asks for another,
  and the log doesn't say which was which. So 20 calls are at most 20 parts, each 16 MiB but the last, which is
  what's left: 335.5 MB at the most, and over 318.8 MB only if none was sent twice. Its speed is at most about 1.4 MB/s for
  the same reason, under a third of the 72 MB video's the day before. It's the only upload in parts on staging so far, so
  nothing over 335.5 MB has gone in parts there; the limit is 500 MB. The ~400 MB video of 2026-12-22 was sent in one
  request, before parts, and what ended it is still not known.

Sources: [R2: configure CORS](https://developers.cloudflare.com/r2/buckets/cors/),
[R2: public buckets](https://developers.cloudflare.com/r2/buckets/public-buckets/),
[R2: upload objects](https://developers.cloudflare.com/r2/objects/upload-objects),
[R2: limits](https://developers.cloudflare.com/r2/platform/limits),
[a report of 100% with part of the file in R2](https://elixirforum.com/t/phoenix-liveview-uploads-with-presigned-urls/56793).
