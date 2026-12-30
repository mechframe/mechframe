# media

The library every module picks images from: covers, member photos, artwork, product shots; and, from 0.2.0, the site's own videos. The contracts are `dev plans/contracts/media.md` and `video-and-players.md` §2 D.

## What it does

An editor uploads an image once and gives it alt text, and any module places it. Each upload is judged by its bytes: PNG, JPEG or WebP only, and refused with a sentence otherwise. It's re-encoded with no metadata, so EXIF, GPS and XMP are gone. It's turned the way its camera meant, converted to sRGB and kept to 2400 px a side. It's stored once in the kernel's public bucket, with copies 480, 960 and 1600 px wide for `srcset`. The library shows where each image is placed, and an image can't be deleted while anything places it. A replace keeps the id, so every page shows the new file.

An editor uploads a video of up to 500 MB, MP4 or WebM, straight from the browser to the public bucket (the kernel's `uploads`, decision 0080). Before a byte is sent the browser checks an MP4's codecs (H.264 and AAC, which every phone plays), plays the file in a `<video>` to read its length and size, and draws its first frame, which becomes the video's own poster. A video has a title, a poster (its first frame, or an image from the library), WebVTT captions and an optional YouTube link, with which the site plays YouTube's and this file if the link goes. It can't be deleted while another module places it.

## Use when / avoid when

Use it when the site's editors upload images that more than one module places, or when photos come from phones and cameras and must lose their metadata before they're public. Use it too when the site plays its own video files, not only YouTube's. Avoid it for audio or documents, which it doesn't take, and for video that must be transcoded, streamed live or uploaded by visitors. Avoid it too for a module's own few images that nothing else places: `storage.put` in that module is enough.

## What it adds

- **Routes**, all staff's, under `/api/media/admin/images`:
  - `POST` uploads, answering 201, or 200 for an image already stored;
  - `GET` lists 40 a page, newest first, with `q`, `missing_alt` and `cursor`;
  - `GET /{id}` reads one image with its uses;
  - `PATCH /{id}` changes the alt text or whether it's only decoration, with `version` (409 `media.changed`);
  - `PUT /{id}/file` replaces the file;
  - `DELETE /{id}` deletes it (409 `media.in_use` while it's placed).
- **Video routes** under `/api/media` (decision 0083):
  - `POST /admin/videos/uploads` a ticket to send one file straight to the bucket (413 `media.video_too_large` past 500 MB, 415 `media.not_video`): one PUT to its `url`, or, for a file over 16 MB, `parts` `{size, count}` and a null `url` (every part is `size` bytes but the last, which is what's left). `POST /admin/videos/uploads/{id}/parts` `{numbers}` → `{links: [{number, url}]}` gives up to 8 parts' links, each for that part's exact length and good for 15 minutes (0.2.9, decision 0115); `DELETE /admin/videos/uploads/{id}` gives it up;
  - `POST /admin/videos` the video a ticket landed, with its length, size and first frame (422 `kernel.upload_mismatch` for bytes that aren't MP4 or WebM);
  - `GET /admin/videos` 40 a page, newest first, with `q`, `no_captions` and `cursor`; `GET /admin/videos/{id}` one, with `used_in`;
  - `PATCH /admin/videos/{id}` its title, poster and YouTube link, with `version` (409 `media.changed`, 422 `media.not_youtube`);
  - `PUT` and `DELETE /admin/videos/{id}/captions`, a WebVTT file of up to 1 MB (422 `media.not_webvtt`);
  - `DELETE /admin/videos/{id}` (409 `media.in_use` naming the places while another module places it);
  - `POST /admin/videos/{id}/uploads` a ticket to replace a video's file, its key under the video's own id, `POST /admin/videos/{id}/uploads/{upload_id}/parts` its parts' links, and `DELETE /admin/videos/{id}/uploads/{upload_id}` gives it up; `PUT /admin/videos/{id}/file` the new file a ticket landed, with its length, size and first frame (422 `kernel.upload_mismatch` for a ticket begun for another video or a new one). The id, title, poster, captions and link stay; the old file and frame are deleted a day later (0.2.4, `dev plans/contracts/video-replace.md`);
  - `GET /videos?ids=`, public, what the site plays, at most 50, cached a minute.
- **The admin page** at `/admin/media`, under Content in the sidebar, with its Images and Video tabs (`?tab=video`).
- **Tables:** `media_image` and `media_use` (migration `media_0001`); `media_video` (`media_0002`).
- **Jobs:** `media.delete_files`, a replaced video's old files deleted a day after the replace (0.2.4).
- **Permissions:**
  - `media.image.upload` (upload and pick) and `media.image.manage` (alt text, replace, delete);
  - `media.video.upload` (upload and pick) and `media.video.manage` (title, poster, captions, link, replace, delete);
  - both go to admin and editor, granted in the migration; an owner holds every permission.
- **Hooks:**
  - seed: three images with alt text;
  - export and erase: a person's images and videos listed, and on erase, who uploaded them forgotten;
  - item references (hook 11): `media.video` ("Videos"), always live, its picture the poster's smallest copy; the web's `refs.upload` offers "Upload a video" where another module adds one, and tells its row when something waits to be sent again (0.2.10);
  - dashboard: "N images have no alt text" (`media.image.manage`), and a Set up step for the public bucket.
- **Body limits:** its two image upload routes take 16 MB (`BODY_LIMITS`, decision 0054); a video's first frame 5 MB and its captions 2 MB. The video itself never passes through the app.

## Settings and env vars

None of its own. Uploads need the kernel's public bucket: `STORAGE_PUBLIC_BUCKET` and `STORAGE_PUBLIC_URL`, with the storage variables. Until they're set, uploads and image addresses answer 503 `media.storage_off`.

## Install notes

`mechframe add embeds`, then `mechframe add media` (media requires embeds from 0.2.0), then the migrations. It needs the kernel 0.1.0-dev.11 or later, which `add` checks (decision 0102): on an older one, run `mechframe upgrade kernel` first. The page's images load from the public bucket's address, which the CSP's `img-src` already allows (`https:`). Pillow and python-multipart are in the kernel's pinned requirements. It requires `embeds` (`^0.1`) for a YouTube link's id. Before the first real video upload, the public bucket needs its CORS policy for the site's address (decision 0080, the owner's step at Cloudflare). `useVideo`'s `<video>` has `crossOrigin="anonymous"`, so the same policy (GET and HEAD) is what lets it and its captions load from the bucket's address at all.

## Extension points

- **Backend:** `media.public` gives `picture(db, id)` and `pictures(db, ids)` to draw an image, `names(db, ids)` to say one in words (its alt text and its file's name; 0.2.15), and `use(db, image_id, owner=, label=, link=)` and `release(db, owner=, keep=)` to record where one is placed; `use_all(db, image_ids, owner=, label=, link=)` records many at once (0.2.20). `owner` is `<module>.<type>:<id>`, in the caller's transaction. `store(db, data, *, filename=, alt=, by=)` takes another module's own image, such as blog's generated cover, through an upload's checks, with its alt text on one line. The same bytes again answer the image already kept, with the alt it already has, not the one sent: read it from the answer. `storage_on()` says whether it can store now (0.1.4).
- **Web:** `public.ts` gives `<ImagePicker title onPick onClose />`, which asks for alt text before placing an image that has none, `<Picture image sizes />`, and `useVideos(ids)` with the type `PublicVideo`, what a site's own page plays (0.2.0). A module that takes many images at once sends each with `uploadImage(file)`, after `imageTooLarge(file)`, from an input that accepts `IMAGE_ACCEPT`, and changes one's alt text with `useImage(id)` and `describeImage(image, { alt, decorative })`; `IMAGE_LIBRARY` is the list's path, for `invalidateQueries({ queryKey: ["get", IMAGE_LIBRARY] })` after (0.2.20). From 0.2.1, `useVideo(video, { onPlay })` gives what a player for one of them needs and draws nothing: the site spreads `props` on its `<video>`, gives `videoRef` to it and `stageRef` to the element that goes full screen, and draws its own bar, big Play, Captions button and `cue` over the picture. Destructure the controls (`const { videoRef, props, state } = useVideo(...)`): ESLint's `react-hooks/refs` rule reads a property named like a ref on a whole object as a ref being read in render. To take turns with the music, `const claim = useExclusive(() => { controls.pause(); })` from audio-player, then `useVideo(video, { onPlay: claim })`; `pause` stays the same function while the element does. The captions track stays off until `toggleCaptions`, then its cues are read, not drawn by the browser. From 0.2.11 it gives the volume too: `volume` (0 to 1, 0 while muted), `setVolume`, and `volumeProps` for a bar the site draws, its words and keys (0 to 100). For an `<input type="range">` instead, leave `volumeProps` out: `min={0} max={1} step={0.01} value={volume} onChange={(event) => { setVolume(event.target.valueAsNumber); }}`. Draw the bar only while `canSetVolume` is true: an iPhone leaves how loud a video is to its own buttons, and keeps only Mute.

## Known limits

- A video's delete waits for a player's save that places it only with featured 0.2.3 or later, which pins what it stores (decision 0092). With an older featured, the video can be deleted all the same as the player is saved, and the player then shows nothing in its place. Upgrade featured with media. A manifest's `conflicts` names modules, not versions, so nothing stops the older pair.
- No audio or documents. Videos are kept as uploaded: no transcoding, resizing, live streams or resumable uploads; one captions file each, in the site's language.
- An upload stops when its tab is closed or reloaded while the file is being sent, which the browser asks about first. Going to another of the site's pages lets a new image or video, or an image's new file, finish, and a note there says how it went; a video's replace stops with its panel while its file is being sent, so Media asks before it's left. Once the bucket has a video's file, the video is made or replaced whether anyone stays or not. Signing out loses an upload: its last step needs the account.
- No crops, focal points or sizes made on request.
- No folders or tags in the library.
- An image's replace deletes its old files after its commit; a video's, a day later, so a page already open plays the old file to its end. One whose delete fails stays in the bucket, unreachable.
- A video's replace still sending when its panel closes is cancelled.

## Source and license

Lifted from VybeSite at `43b64c6`: `backend/app/services/media_service.py`, its tests, `backend/app/models/media_image.py` and `frontend/src/components/ImagePicker.tsx`. The owner's code, proprietary. Its files are kept in the kernel's public bucket here, not in the database as VybeSite keeps them.
