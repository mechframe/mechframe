// media's web binding (SPEC.md section 8; dev plans/contracts/media.md and
// video-and-players.md §2 D): the library's admin page, under Content in the
// sidebar, with its Images and Video tabs. Other modules place its images with
// `public.ts`'s ImagePicker and Picture, read its videos with `useVideos`, and
// offer "Upload a video" where they add one, through `refs.upload`.
import { defineModule } from "@/kernel";

export default defineModule({
  id: "media",
  routes: {
    public: [],
    member: [],
    admin: [{ path: "/admin/media", lazy: () => import("./pages/AdminMedia"), permission: "media.image.upload" }],
  },
  slots: {
    "nav.admin": [{ label: "Media", to: "/admin/media", section: "Content", icon: "upload", permission: "media.image.upload" }],
    "refs.upload": [
      {
        type: "media.video",
        label: "Upload a video",
        hint: "MP4 or WebM, up to 500 MB. It goes into Media too.",
        into: "Media",
        accept: "video/mp4,video/webm",
        multiple: false,
        permission: "media.video.upload",
        lazy: () => import("./components/videoUploader"),
      },
    ],
  },
});
