# Changelog: galleries

## 0.1.1

- Added: an album's photos can be pasted, or taken with a phone's camera (the kit's `UploadBox`, decision 0157), beside chosen and dropped. A file that's too big or of another kind is named before anything is sent.
- It needs media 0.2.23 or later.
- Changed: when an album goes live is picked with the kit's `DatePicker` (decision 0158): Tomorrow at 9 AM, Friday, Monday, or a day and time of its own, then the whole of it in words, the weekday and the time zone with it. A time that's gone by, or one the clocks skip, is refused in the page.
- Changed: an album's day offers Today and Yesterday, and says its weekday.
- **To upgrade:** copy the module's files again over the site's. No migration, and no route or answer changes. It needs the kernel `0.1.0-dev.31` or later, so upgrade the kernel first.

## 0.1.0

- The first build (`dev plans/contracts/galleries.md`, decision 0151):
  - an album is a title, an address, a day, a place, who took the photos, a few words and up to 500 of the media library's images in order, each with a caption, drafted, scheduled and published through the kernel's lifecycle;
  - many files uploaded at once, two at a time, landing in the order of their names whichever is up first, with each refusal named, Try again, and the uploads going on while other admin pages are used;
  - the photos dragged, or ticked and moved or removed together, each change saved as it's made; the words saved with Save, and neither in the other's way;
  - the albums at `/photos` and one at `/photos/:slug`, its photos in rows of one height with none cropped, and one full screen by swipe, arrow key or button at an address of its own; with their server copy (`CollectionPage`, `ImageGallery`, the sitemap), which a site may draw itself on `public.ts`'s hooks;
  - Content › Photo albums and its editor, with History and Trash;
  - search, item references (`galleries.album`) and the seed;
  - `public.py`'s `latest`, and `public.ts`'s `useAlbums`, `useAlbum`, `useAlbumPhotos`, `AlbumCard`, `AlbumLine` and `AlbumPhotos`.
