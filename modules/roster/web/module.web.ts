// roster's web binding (SPEC.md section 8; dev plans/contracts/roster.md): the
// Collective page at /collective and a member's page at /collective/:slug,
// Members under Collective in the sidebar for anyone who may edit a profile
// (staff see every one, a member their own), a profile's editor at
// /admin/roster/:id, Collective in the site's header, and the "Collective"
// section of Settings.
import { defineModule } from "@/kernel";

import { EDIT } from "./api";

export default defineModule({
  id: "roster",
  routes: {
    public: [
      { path: "/collective", lazy: () => import("./pages/Collective") },
      { path: "/collective/:slug", lazy: () => import("./pages/Member") },
    ],
    member: [],
    admin: [
      { path: "/admin/roster", lazy: () => import("./pages/RosterAdmin"), permission: EDIT },
      // A profile's editor has an address of its own, so the kit's guard asks before another replaces it.
      { path: "/admin/roster/:id", lazy: () => import("./pages/ProfileEditor"), permission: EDIT },
    ],
  },
  slots: {
    "nav.public": [{ label: "Collective", to: "/collective" }],
    "nav.admin": [{ label: "Members", to: "/admin/roster", section: "Collective", icon: "people", permission: EDIT }],
    "admin.settings.section": [{ id: "roster", title: "Collective", lazy: () => import("./settings/CollectiveSettings") }],
  },
});
