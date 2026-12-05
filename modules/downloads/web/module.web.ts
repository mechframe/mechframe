// downloads' web binding (SPEC.md section 8; dev plans/contracts/marketplace.md §2 C):
// Downloads under Marketplace in the admin's sidebar, the page an emailed key opens at
// /downloads/:key, and the account's Downloads. Its "Resend download links" part
// (`ResendLinks`) fills shop's order panel once the kernel has the slot
// `shop.order.actions` (shop 0.1.1, decision 0089).
import { defineModule } from "@/kernel";

import { MANAGE_FILES } from "./api";

export default defineModule({
  id: "downloads",
  routes: {
    public: [{ path: "/downloads/:key", lazy: () => import("./pages/KeyPage") }],
    member: [],
    admin: [{ path: "/admin/downloads", lazy: () => import("./pages/AdminDownloads"), permission: MANAGE_FILES }],
  },
  slots: {
    "nav.admin": [{ label: "Downloads", to: "/admin/downloads", section: "Marketplace", icon: "lock", permission: MANAGE_FILES }],
    "account.section": [{ id: "downloads", title: "Downloads", lazy: () => import("./AccountDownloads") }],
  },
});
