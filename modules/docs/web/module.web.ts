// docs' web binding (SPEC.md section 8; dev plans/contracts/docs.md): the guides at
// /docs, one folder deep, each edge to edge since the page brings its own menu, and
// Docs in the site's header while there's a guide to read. A site's own code may
// draw these addresses instead.
import { defineModule } from "@/kernel";

import { headerLink } from "./api";

export default defineModule({
  id: "docs",
  routes: {
    public: [
      { path: "/docs", lazy: () => import("./pages/GuidePage"), bleed: true },
      { path: "/docs/:page", lazy: () => import("./pages/GuidePage"), bleed: true },
      { path: "/docs/:folder/:page", lazy: () => import("./pages/GuidePage"), bleed: true },
    ],
    member: [],
    admin: [],
  },
  slots: {},
  links: { "nav.public": headerLink },
});
