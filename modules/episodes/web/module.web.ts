// episodes' web binding (SPEC.md section 8; dev plans/contracts/episodes.md): the
// list at /episodes and an episode at /episodes/:slug, which a site's own code may
// draw instead, Episodes in the site's header, and Episodes under Content in the
// admin's sidebar for staff holding `episodes.episode.manage`.
import { defineModule } from "@/kernel";

import { MANAGE } from "./api";

export default defineModule({
  id: "episodes",
  routes: {
    public: [
      { path: "/episodes", lazy: () => import("./pages/Episodes") },
      { path: "/episodes/:slug", lazy: () => import("./pages/Episode") },
    ],
    member: [],
    admin: [
      { path: "/admin/episodes", lazy: () => import("./pages/AdminEpisodes"), permission: MANAGE },
      { path: "/admin/episodes/:id", lazy: () => import("./pages/AdminEpisode"), permission: MANAGE },
    ],
  },
  slots: {
    "nav.public": [{ label: "Episodes", to: "/episodes" }],
    "nav.admin": [{ label: "Episodes", to: "/admin/episodes", section: "Content", icon: "play", permission: MANAGE }],
  },
});
