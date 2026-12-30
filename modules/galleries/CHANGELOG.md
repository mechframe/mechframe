# Changelog: galleries

## 0.1.0

- The first build (`dev plans/contracts/galleries.md`, decision 0151):
  - an album is a title, an address, a day, a place, who took the photos, a few words and up to 500 of the media library's images in order, each with a caption, drafted, scheduled and published through the kernel's lifecycle;
  - many files uploaded at once, two at a time, landing in the order of their names whichever is up first, with each refusal named, Try again, and the uploads going on while other admin pages are used;
  - the photos dragged, or ticked and moved or removed together, each change saved as it's made; the words saved with Save, and neither in the other's way;
  - the albums at `/photos` and one at `/photos/:slug`, its photos in rows of one height with none cropped, and one full screen by swipe, arrow key or button at an address of its own; with their server copy (`CollectionPage`, `ImageGallery`, the sitemap), which a site may draw itself on `public.ts`'s hooks;
  - Content › Photo albums and its editor, with History and Trash;
  - search, item references (`galleries.album`) and the seed;
  - `public.py`'s `latest`, and `public.ts`'s `useAlbums`, `useAlbum`, `useAlbumPhotos`, `AlbumCard`, `AlbumLine` and `AlbumPhotos`.
