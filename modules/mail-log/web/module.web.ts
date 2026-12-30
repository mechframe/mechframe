// mail-log's web binding (SPEC.md section 8; dev plans/contracts/mail-log.md): Email log,
// under the Dashboard in the admin's sidebar, since every part of the site sends mail.
import { defineModule } from "@/kernel";

import { READ } from "./api";

export default defineModule({
  id: "mail-log",
  routes: {
    public: [],
    member: [],
    admin: [{ path: "/admin/mail", lazy: () => import("./pages/AdminMail"), permission: READ }],
  },
  slots: {
    "nav.admin": [{ label: "Email log", to: "/admin/mail", icon: "mail", permission: READ }],
  },
});
