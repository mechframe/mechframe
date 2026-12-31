// What other modules' web bindings may import from media (SPEC 7), when they
// list media in `requires`: the picker that places a library image, and the
// picture that draws one. A module that takes many images at once, such as an
// album's photos, sends each through the library's own upload and draws its own list.
export { ImagePicker } from "./components/ImagePicker";
export type { ImagePickerProps } from "./components/ImagePicker";
export { Picture } from "./components/Picture";
export type { PictureImage, PictureProps } from "./components/Picture";
/** Where the library's list is read, for a module that adds to it and has it read again. */
export { LIBRARY as IMAGE_LIBRARY } from "./api";
export type { Image } from "./api";
export { ACCEPT as IMAGE_ACCEPT, KINDS as IMAGE_KINDS, MAX_BYTES as IMAGE_MAX_BYTES, describeImage, tooLarge as imageTooLarge, uploadImage } from "./components/upload";
export { useImage } from "./components/library";
export type { PublicVideo, Poster } from "./api";
export { useVideos } from "./components/publicVideos";
// The player's logic, for a site to draw (the video contract's §2 E).
export { useVideo } from "./components/useVideo";
export type { SliderProps, UseVideoOptions, VideoControls, VideoProps, VideoState } from "./components/useVideo";
