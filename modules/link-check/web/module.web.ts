// link-check's web binding (SPEC.md section 8; dev plans/contracts/link-check.md): Links,
// under the Dashboard in the admin's sidebar, since it's about every part of the site.
import { defineModule } from "@/kernel";

import { READ } from "./api";

export default defineModule({
  id: "link-check",
  routes: {
    public: [],
    member: [],
    admin: [{ path: "/admin/links", lazy: () => import("./pages/AdminLinks"), permission: READ }],
  },
  slots: {
    "nav.admin": [{ label: "Links", to: "/admin/links", icon: "link", permission: READ }],
  },
});
