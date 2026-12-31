// snag-list's web binding (SPEC.md section 8; dev plans/contracts/snag-list.md): the flag on
// the site's own pages, for staff alone, and the Snag list under the Dashboard in the admin's
// sidebar, since it's about every part of the site.
import { defineModule } from "@/kernel";

import { MANAGE, PAGE } from "./api";

export default defineModule({
  id: "snag-list",
  routes: {
    public: [],
    member: [],
    admin: [{ path: PAGE, lazy: () => import("./pages/AdminSnags"), permission: MANAGE }],
  },
  slots: {
    "nav.admin": [{ label: "Snag list", to: PAGE, icon: "flag", permission: MANAGE }],
    "site.tools": [{ id: "flag", lazy: () => import("./tool/SnagTool"), permission: MANAGE }],
  },
});
