// redirects' web binding (SPEC.md section 8; dev plans/contracts/redirects.md): Old
// addresses, under the Dashboard in the admin's sidebar, since it's about every part of the
// site.
import { defineModule } from "@/kernel";

import { MANAGE, PAGE } from "./api";

export default defineModule({
  id: "redirects",
  routes: {
    public: [],
    member: [],
    admin: [{ path: PAGE, lazy: () => import("./pages/AdminRedirects"), permission: MANAGE }],
  },
  slots: {
    "nav.admin": [{ label: "Old addresses", to: PAGE, icon: "external", permission: MANAGE }],
  },
});
