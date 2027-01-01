// error-desk's web binding (SPEC.md section 8; dev plans/contracts/error-desk.md §4): Page
// errors, under the Dashboard in the admin's sidebar, since they're about every part of the
// site. What hears of them in a visitor's browser is the kernel's.
import { defineModule } from "@/kernel";

import { MANAGE, PAGE } from "./api";

export default defineModule({
  id: "error-desk",
  routes: {
    public: [],
    member: [],
    admin: [{ path: PAGE, lazy: () => import("./pages/AdminErrors"), permission: MANAGE }],
  },
  slots: {
    "nav.admin": [{ label: "Page errors", to: PAGE, icon: "warning", permission: MANAGE }],
  },
});
