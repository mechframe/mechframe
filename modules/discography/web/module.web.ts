// discography's web binding (SPEC.md section 8; dev plans/contracts/discography.md):
// the library at /music, each live release at /music/:release and each track that
// plays at /music/:release/:track; Albums, Tracks and Credits under Music in the
// sidebar, in the boards' order, with the album editor; Music in the header; and
// the Dashboard's "Plays this week" (0.1.1); and "Upload a track", a single from a
// file, for a picker that adds tracks (0.1.6).
import { defineModule } from "@/kernel";

import { ACCEPT, MANAGE } from "./api";

export default defineModule({
  id: "discography",
  routes: {
    public: [
      { path: "/music", lazy: () => import("./pages/Music") },
      { path: "/music/:release", lazy: () => import("./pages/Release") },
      { path: "/music/:release/:track", lazy: () => import("./pages/Track") },
    ],
    member: [],
    admin: [
      { path: "/admin/music", lazy: () => import("./pages/AdminMusic"), permission: MANAGE },
      { path: "/admin/music/tracks", lazy: () => import("./pages/AdminTracks"), permission: MANAGE },
      { path: "/admin/music/credits", lazy: () => import("./pages/AdminCredits"), permission: MANAGE },
      { path: "/admin/music/:id", lazy: () => import("./pages/AdminRelease"), permission: MANAGE },
    ],
  },
  slots: {
    "nav.public": [{ label: "Music", to: "/music" }],
    "nav.admin": [
      { label: "Albums", to: "/admin/music", section: "Music", icon: "music", permission: MANAGE },
      { label: "Tracks", to: "/admin/music/tracks", section: "Music", icon: "music", permission: MANAGE },
      { label: "Credits", to: "/admin/music/credits", section: "Music", icon: "music", permission: MANAGE },
    ],
    "admin.dashboard.widget": [{ lazy: () => import("./widgets/PlaysCard"), permission: MANAGE }],
    // "Upload a track" wherever a track is added, featured's picker first (0.1.6, decision 0081).
    "refs.upload": [
      {
        type: "discography.track",
        label: "Upload a track",
        hint: "WAV, AIFF, FLAC, Ogg or MP3, up to 500 MB each. Each one goes into Music as a single, named after its file.",
        into: "Music",
        accept: ACCEPT,
        multiple: true,
        permission: MANAGE,
        lazy: () => import("./singles"),
      },
    ],
  },
});
