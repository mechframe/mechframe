// community's web binding (SPEC.md section 8; dev plans/contracts/community.md §2): the
// Community page at /community (the first channel) and /community/:slug, Community in the
// site's header, and Channels under Community in the admin's sidebar for those who run
// them, at /admin/community. The page runs full bleed: its hero and the chat set their own
// edges, as the Community board draws them.
import { defineModule } from "@/kernel";

import { MANAGE } from "./api";

export default defineModule({
  id: "community",
  routes: {
    public: [
      { path: "/community", lazy: () => import("./pages/Community"), bleed: true },
      { path: "/community/:slug", lazy: () => import("./pages/Community"), bleed: true },
    ],
    member: [],
    admin: [{ path: "/admin/community", lazy: () => import("./pages/AdminChannels"), permission: MANAGE }],
  },
  slots: {
    "nav.public": [{ label: "Community", to: "/community" }],
    "nav.admin": [{ label: "Channels", to: "/admin/community", section: "Community", icon: "chat", permission: MANAGE }],
  },
});
