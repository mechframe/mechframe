# galleries

Photo albums, one for each show, job or day out: many photos uploaded at once, put in order, captioned, and looked through full screen. The contract is `dev plans/contracts/galleries.md`; decision 0151 records the module.

## What it does

An editor gives an album a title and a day, picks eighty photos at once and watches them go up. They go two at a time and land in the order of their names, the order a camera numbers them, whichever is up first; one that's refused is named, says why, and the rest land. Going to another admin page doesn't stop them, and closing the tab asks. Then the photos are tiles: dragged to their place, or ticked and moved or removed together, each opened to write its caption and its alt text, with Next going on to the one after.

**Two ways of saving, on purpose.** What's done to the photos is saved as it's done, so a closed tab never costs eighty uploads. The album's words (title, date, place, who took them, a few lines, the address) wait for Save, with the kit's unsaved-changes guard and save conflict. Changing photos never moves the album's `version`, so the two don't get in each other's way, and two people adding photos at once both succeed.

A visitor sees the photos in rows of one height, each as wide as its shape and none cropped. One opens full screen, and moves on by swipe, arrow key or button. It's at an address of its own (`/photos/summer-show?photo=<id>`), so it can be sent to a friend, and Back closes it.

A photo is an image of the media library's: cleaned there of where it was taken, stored in the sizes a phone and a computer need, and kept from being deleted while an album has it. Nothing here stores a file.

The editor's History lists the last 50 changes and brings one back, its photos, their order and their captions with it, and a deleted album waits in Trash for 30 days: both through the kernel's hook 15.

## Use when / avoid when

- Use when: there are many photos of one event or job, and people should be able to look through them.
- Use when: photos arrive dozens at a time and nobody wants to place them one by one.
- Avoid when: each picture is a work of its own, with an artist, a page and words; use `portfolio`.
- Avoid when: one page needs a picture or two among its words; use `media`, through `pages` or `blog`.
- Avoid when: they're videos; use `episodes` for YouTube's, or `media` for the site's own files.

## What it adds

- **Routes**, under `/api/galleries`:
  - public, published albums only: `GET /albums?cursor=&limit=` (newest day first, 24 a page, 60 at most), `GET /albums/{slug}` (with its first 60 photos; 404 `galleries.album_not_found`) and `GET /albums/{slug}/photos?cursor=&limit=` (the rest, 100 a page at most);
  - `galleries.album.manage`, the words: `GET /admin/albums?q=&cursor=&limit=`, `POST /admin/albums` (201, a draft), `GET`, `PATCH` (with `version`) and `DELETE /admin/albums/{id}`, `POST /admin/albums/{id}/publish` (`{at?}`) and `/unpublish`;
  - `galleries.album.manage`, the photos, each answering all of them: `POST /admin/albums/{id}/photos` (`{image_ids}`, up to 100, onto the end), `/photos/move` (`{ids, before}`), `/photos/remove` (`{ids}`), `PATCH /photos/{photo_id}` (`{caption}`) and `PUT /cover` (`{photo_id}`, or null for the first photo);
  - refusals: 409 `galleries.changed` (with the album as it is now) and `galleries.slug_taken`; 422 `galleries.image_not_found`, `galleries.photo_not_found`, `galleries.too_many_photos`, `galleries.no_photos` (an empty album can't go live), `galleries.last_photos` (nor can a live one be emptied) and the schema's own.
- **Public pages:** the albums at `/photos`, one at `/photos/:slug`, and Photos in the site's header. A site that wants its own look draws the same addresses in its own code, and the site's win. The server copy answers both, with a `CollectionPage` for the list and an `ImageGallery` for an album, and the sitemap lists them.
- **The admin pages**, under the sidebar's Content: Photo albums, `/admin/galleries` (each album's cover, title, state, day and count; search by title or place), and the editor, `/admin/galleries/:id`.
- **Tables:** `galleries_album` and `galleries_photo` (migration `galleries_0001`, branch `galleries`).
- **Permission:** `galleries.album.manage` (admin, editor). Uploading, and picking from the library, needs media's `media.image.upload` too, and writing alt text both that and `media.image.manage`; the same two roles have both.
- **Hooks:** lifecycle and search (`galleries.album`: title, place, words and captions), item references (`refs.py`, "Photo albums", so `featured` can show one), server copy, versions and the trash (hook 15), and the seed (a live album of nine drawn pictures and a draft of three).
- **Events, jobs, notifications:** none.

## Settings and env vars

None. Uploads need the site's storage (the kernel's `S3_*` variables), as media's do.

## Install notes

`mechframe add galleries` (it needs `media`, 0.2.23 or later, whose own upload it sends each file through), then the migrations.

## Extension points

- **Web, `@/modules/galleries/public`:** `useAlbums({ limit })`, `useAlbum(slug)`, `useAlbumPhotos(album)` (the photos it came with, then the rest as `more` is called), `AlbumCard` (`level` 2 or 3), `AlbumLine`, `AlbumPhotos` (the rows and the full-screen view), `PHOTOS`, `albumPath(slug)`, `dayWords(day)`, `countWords(count)`, and the types. A homepage shows the last three:

  ```tsx
  const albums = useAlbums({ limit: 3 }).data?.pages[0]?.items ?? [];
  ```

- **Backend, `galleries.public`:** `latest(db, limit=)`, each album as the public list answers it, for a site's own server copy.
- `refs.py` gives `galleries.album` to any module that points at things through `kernel.refs`.
- A theme sets the height of a row of photos with `--mf-galleries-row` on `.mf-galleries-rows`.

## Known limits

- An album holds 500 photos. What media refuses, an album refuses: over 15 MB, a GIF, a HEIC file. An iPhone turns its own HEIC photos into JPEG as they're picked in a browser.
- The library keeps a photo at 2,400 px at most, so an album isn't a backup of the originals.
- The order is the files' names. Photos from two cameras come one camera after the other. One sent again after it failed goes after those that are in.
- The library keeps one of two files that are the same, so a photo sent twice is in the album once, and the editor says so.
- Alt text is the library's own: it goes with the photo everywhere on the site.
- A photo has no page of its own, only an address that opens it on its album's.
- Nothing downloads a photo or an album, and there are no comments or reactions under one.
- A changed address leaves the old one a 404: no moves are kept.
- A version that comes back leaves out a photo deleted from the library since, and says so.

## Source and license

New code for MechFrame, proprietary (decision 0008).
