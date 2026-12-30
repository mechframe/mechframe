---
feature: The galleries module, photo albums by event: many photos uploaded at once, put in order, with captions, and looked through full screen
status: built on its recommended answers (§8), each easy to change before a site counts on it
approved: the module, by the owner, 2026-12-29 (rated Must) and 2026-12-30 ("get as much done on MechFrame itself"); the calls in §8 are this contract's own
plan: `docs/plans/module-roadmap.md`, wave 2b, brought forward
pr: one, its number read from GitHub after the push; decision 0151; migration `galleries_0001`; media 0.2.20, which it needs; no change to SPEC or the kernel
---

# Contract: `galleries`

## 1. Goal

After a show, a job or an open day there are eighty photos on a phone or a camera. The owner makes an album, picks all eighty at once, sees them go up, drops the bad ones, and puts it live. A visitor opens the album, taps a photo and goes through them full screen, by swipe, arrow key or button, and can send a friend the link to one.

**Next to the modules already here:**
- `media` keeps every image, and takes one at a time. An album's photos are media's images, so each is cleaned of where it was taken, stored in the sizes a phone and a computer need, and kept from being deleted while an album shows it. Nothing here stores a file.
- `portfolio` shows one picture as a piece of work, with its artist, its own page and its own words. Eighty photos of one night aren't eighty pieces.
- `featured` may show an album (hook 11).

## 2. Interfaces

### media 0.2.20 (in the same PR, first)

Nothing changes for a site that has media and not galleries, but for one fault noted when 0.2.19 landed: the image picker's form stayed showing behind "Your alt text isn't saved. Leave it?".

- **Web**, `@/modules/media/public`: `uploadImage(file)` (one file through the library's own upload, the tab held until it answers), `imageTooLarge(file)`, `IMAGE_ACCEPT`, `useImage(id)`, `describeImage(image, { alt, decorative })` and `IMAGE_LIBRARY` (where the library's list is read, to have it read again), so a module that takes many files draws its own list and leaves the library's rules where they are.
- **Backend**, `media.public.use_all(db, image_ids, owner=, label=, link=)`: `use` for many images in one statement.

### galleries 0.1.0 (requires the kernel and `media >=0.2.20`; decision 0151)

**An album** (content type `galleries.album`, "Photo album"):

| Field | What it holds |
|---|---|
| `title` | 1 to 200 characters, one line |
| `slug` | its address, made from the title and editable, 120 at most, unique |
| `date` | the day it happened, today unless changed; what the list is ordered by |
| `place` | where, 120 at most, or empty |
| `credit` | who took them ("Photos by …"), 120 at most, or empty |
| `about` | up to 2,000, plain text, line breaks kept |
| photos | up to 500, in order: each an image of the library's, once an album, with a caption of up to 300 or none |
| `cover_id` | the photo that stands for it; with none chosen, its first |
| lifecycle | draft, scheduled or published, and `version`, which counts saves of the words |

**Permission:** `galleries.album.manage`, "Add, edit, publish and delete photo albums" (admin, editor). Uploading needs media's `media.image.upload` too, and writing alt text `media.image.manage`, which the same roles have.

**HTTP** (`/api/galleries`).

Public reads, published albums only:
- `GET /albums?cursor=&limit=` → `{items: [LiveAlbum], next_cursor}`, newest date first; `limit` 1 to 60, 24 when left out. `LiveAlbum` is `{id, slug, title, date, place, count, cover: Picture | null, path}`.
- `GET /albums/{slug}` → the same with `about`, `credit` and `photos`, its first 60 as `{items, next_cursor}`; 404 `galleries.album_not_found`.
- `GET /albums/{slug}/photos?cursor=&limit=` → the rest, up to 100 a page. `Photo` is `{id, number, caption, picture}`, `number` from 1.

Admin (`manage`):
- `GET /admin/albums?q=&cursor=&limit=`; `POST /admin/albums` → 201, a draft; `GET`, `PATCH` (`{version, ...any field}`) and `DELETE /admin/albums/{id}`; `POST …/publish` `{at?}` and `…/unpublish`.
- `POST /admin/albums/{id}/photos` `{image_ids}`: 1 to 100 of the library's images onto the end, in the order given. One that's already there is left where it is and counted in `already`.
- `PATCH /admin/albums/{id}/photos/{photo_id}` `{caption}`.
- `POST /admin/albums/{id}/photos/move` `{ids, before}`: those photos, together and in the album's order, before another or, with null, at the end.
- `POST /admin/albums/{id}/photos/remove` `{ids}`: off the album; the library keeps them.
- `PUT /admin/albums/{id}/cover` `{photo_id}`, or null for the first photo.
- Each photo route answers `{photos, cover_id, updated_at, already}`, the album's photos whole. None takes a `version`, nor moves it: adding, moving and removing are asked of the photos as they are, so two people uploading at once both succeed, and words being typed meanwhile still save. Each keeps a version for History. A photo that's gone is passed over in a move or a removal; a caption for one is a 404, and naming one as `before` or as the cover a 422.

Refusals: 409 `galleries.changed` and `galleries.slug_taken`; 422 `galleries.image_not_found`, `galleries.photo_not_found`, `galleries.too_many_photos`, `galleries.no_photos` (an album with none isn't put live) and `galleries.last_photos` (nor is a live one emptied), and the schema's own.

**Pages:** the module draws `/photos` and `/photos/:slug`; a site that wants its own look draws the same addresses, and the site's win.
- **The list:** a card for each album, with its cover, title, day, place and how many photos.
- **An album:** its title, day, place, words and credit, then the photos in rows of one height, each as wide as its shape, none cropped, in order, more of them as they're asked for.
- **Full screen:** a photo at `/photos/<slug>?photo=<id>`, so Back closes it and the address can be sent. Next and Previous by button, arrow key or swipe; Home and End; Escape or Close, which puts the focus on the photo last looked at. Its caption, "12 of 80" and Copy link. The photos either side load ahead. Nothing slides under `prefers-reduced-motion`.

**For a site's own pages:** web, `@/modules/galleries/public`: `useAlbums({ limit })`, `useAlbum(slug)`, `useAlbumPhotos(album)`, `<AlbumCard album />`, `<AlbumLine album />`, `<AlbumPhotos album />` (the rows and the full-screen view), `PHOTOS`, `albumPath(slug)`, `dayWords(day)`, `countWords(count)` and the types. Backend, `galleries.public`: `latest(db, limit=)`.

**Server copy** (SPEC 9): the list; and each album with its title, day, place, words, credit and first 60 photos, each an image with its alt text and its caption, with an `ImageGallery` JSON-LD whose photos are `ImageObject`s. The canonical has no `photo` in it.

**What a screen reader hears** of a photo: its alt text, else its caption, else "Photo 12 of 80", never a file's name.

**Hooks:** lifecycle; search (title, place, words, captions); item references (`galleries.album`); versions and the trash (hook 15: the words, the cover, and the photos with their order and captions); server copy; the seed (two albums of drawn pictures). It holds nothing about a person who has an account, so there's no export or erase. No settings, events, jobs or host variables.

**Admin screens**, one column at 390 px, under the sidebar's Content:
- **`/admin/galleries`:** each album's cover, title, day, how many photos and a pill. Search by title or place, and Add an album.
- **`/admin/galleries/<id>`:** Title, Date, Place, Photos by, Words, Address, saved with Save. Below, **Photos**, which are saved as they're changed:
  - **Upload photos** takes as many files as are picked, or dropped on the card. They go up two at a time, in the order of their names (a camera's order), and land in that order whichever finishes first. A line says "12 of 80 are up"; each that fails is named, says why, and has Try again unless it would be refused again. The library keeps one of two files that are the same, so the line says how many were in the album already. Stop the rest drops those that haven't started. Going to another admin page doesn't stop them, and closing the tab asks.
  - **From the library** places one that's already there.
  - The photos as tiles, each with its number, and what it lacks. One is dragged to its place; or a few are ticked (Shift ticks a run of them), and Move to the start, Move to the end and Remove act on them all.
  - A tile opens the photo: its caption, its alt text, Make it the cover, Move earlier, Move later, Remove, and Previous and Next, which save what's typed on the way, so eighty are captioned without closing it.
  - A note counts the photos with neither alt text nor a caption, and opens the first.
- A new album asks for its title and date alone, then opens.

## 3. Data

Branch `galleries`, migration `galleries_0001`. `galleries_album`: the fields above, the lifecycle's three, `version`, `created_at`, `updated_at`, indexed by status and date. `galleries_photo`: `id`, `album_id` (cascade), `image_id` (media's id, no foreign key; once an album), `caption`, `position` (from 1 with no gaps, kept under the album's row lock), `created_at`. Each photo is placed with `media.use_all` as `galleries.album:<id>`.

## 4. Files

`modules/media/` (0.2.20); `modules/galleries/` whole; decision 0151; `portfolio`'s (0.1.9) and the guide's lines on when to use which; the generated files. SPEC and the kernel don't change.

## 5. Out of scope

- Videos in an album; `media` and `episodes` have those.
- Albums in folders, tags, people named in photos, and a password on an album.
- A button to download a photo or a whole album, and prints for sale.
- Comments and reactions under an album: later, through the slots they have.
- Alt text written by AI: later, for every image, in `media`.

## 6. Limits to know

- What media refuses, an album refuses: over 15 MB, a GIF, a HEIC file. An iPhone turns its own HEIC photos into JPEG as they're picked in a browser.
- The site keeps a photo at 2,400 px at most, so an album isn't a backup of the originals.
- The order is the files' names. Photos from two cameras come one camera after the other, and one sent again after it failed goes after those that are in.
- A changed address leaves the old one a 404: no moves are kept.

## 7. Acceptance

1. A draft is in no public read, search, sitemap or server copy; an album with no photos can't go live.
2. Eighty files picked at once are all in the album, in the order of their names, whichever upload ends first; one refused is named and the rest land.
3. Two people adding at once both land, with no gap or repeat in the numbers.
4. A photo in an album can't be deleted from the library; taken off, or once the album is gone from the trash, it can.
5. An earlier version brings back the photos that are still in the library, their order and captions, and says what couldn't come.
6. The full-screen view works from the keyboard and by touch, gives the focus back, is closed by Back, and opens from a link to any photo, past the first page of them too.
7. Every page at 1440 and 390 px passes axe in both themes; the server copy passes SPEC 16's public pages row.

## 8. Answers taken, each easy to change before a site counts on it

1. **The address is `/photos`, and the menu says Photos.** "Gallery" also means a place that shows art, which is `/art`.
2. **A photo's place and caption save at once; the words wait for Save.** Eighty uploads behind one Save would be eighty photos lost with a closed tab.
3. **Rows, not squares.** Squares cut heads off; rows show each photo whole.
4. **A photo has no page of its own,** only an address that opens it. Eighty thin pages an album is what a search engine marks a site down for.
5. **No download button.** It's a choice about the photographer's rights, so it should be asked for.
