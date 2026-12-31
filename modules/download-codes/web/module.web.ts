// download-codes' web binding (SPEC.md section 8; dev plans/contracts/download-codes.md): the
// page a code is typed on, at /code, and Download codes under Marketplace in the admin's sidebar.
import { defineModule } from "@/kernel";

import { MANAGE, PAGE, PATH } from "./api";

export default defineModule({
  id: "download-codes",
  routes: {
    public: [{ path: PATH, lazy: () => import("./pages/Code") }],
    member: [],
    admin: [{ path: PAGE, lazy: () => import("./pages/AdminDownloadCodes"), permission: MANAGE }],
  },
  slots: {
    "nav.admin": [{ label: "Download codes", to: PAGE, section: "Marketplace", icon: "lock", permission: MANAGE }],
  },
});
