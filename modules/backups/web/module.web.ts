// backups' web binding (SPEC.md section 8; dev plans/contracts/backups.md): Backups,
// right under the Dashboard in the admin's sidebar, since it's about the whole site
// and no one part of it.
import { defineModule } from "@/kernel";

import { READ } from "./api";

export default defineModule({
  id: "backups",
  routes: {
    public: [],
    member: [],
    admin: [{ path: "/admin/backups", lazy: () => import("./pages/AdminBackups"), permission: READ }],
  },
  slots: {
    "nav.admin": [{ label: "Backups", to: "/admin/backups", icon: "shield", permission: READ }],
  },
});
