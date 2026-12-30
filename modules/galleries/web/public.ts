// What a site's own pages (and other modules listing galleries in `requires`) may
// import from galleries' web, as `@/modules/galleries/public` (SPEC 7, decision
// 0057): the public reads, a card for a list, an album's photos with their
// full-screen view, and their types.
export { AlbumCard, AlbumLine } from "./components/AlbumCard";
export type { AlbumCardProps } from "./components/AlbumCard";
export { AlbumPhotos } from "./components/AlbumPhotos";
export type { AlbumPhotosProps } from "./components/AlbumPhotos";
export { useAlbum, useAlbumPhotos, useAlbums } from "./reads";
export type { AlbumPhotosRead, UseAlbums } from "./reads";
export { PHOTOS, albumPath, countWords, dayWords } from "./api";
export type { GalleryPhoto, LiveAlbum, LiveAlbumPage, Picture as GalleryPicture } from "./api";
