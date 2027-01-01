// site-watch's web binding (SPEC.md section 8; dev plans/contracts/site-watch.md §4): Site
// watch, under the Dashboard in the admin's sidebar, and one site on an address of its own.
import { defineModule } from "@/kernel";

import { MANAGE, PAGE } from "./api";

export default defineModule({
  id: "site-watch",
  routes: {
    public: [],
    member: [],
    admin: [
      { path: PAGE, lazy: () => import("./pages/AdminSites"), permission: MANAGE },
      { path: `${PAGE}/:id`, lazy: () => import("./pages/AdminSite"), permission: MANAGE },
    ],
  },
  slots: {
    "nav.admin": [{ label: "Site watch", to: PAGE, icon: "bell", permission: MANAGE }],
  },
});
