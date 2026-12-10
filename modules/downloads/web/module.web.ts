// downloads' web binding (SPEC.md section 8; dev plans/contracts/marketplace.md §2 C):
// Downloads under Marketplace in the admin's sidebar, the page an emailed key opens at
// /downloads/:key, the account's Downloads, and "Resend download links" on shop's order
// panel (the slot `shop.order.actions`, decision 0089), for those who manage access.
// The page opens for those who manage files or access (decision 0097), and draws
// each card for its own permission.
import { defineModule } from "@/kernel";

import { MANAGE_ACCESS, MANAGE_FILES } from "./api";

const EITHER = { anyOf: [MANAGE_FILES, MANAGE_ACCESS] };

export default defineModule({
  id: "downloads",
  routes: {
    public: [{ path: "/downloads/:key", lazy: () => import("./pages/KeyPage") }],
    member: [],
    admin: [{ path: "/admin/downloads", lazy: () => import("./pages/AdminDownloads"), permission: EITHER }],
  },
  slots: {
    "nav.admin": [{ label: "Downloads", to: "/admin/downloads", section: "Marketplace", icon: "lock", permission: EITHER }],
    "account.section": [{ id: "downloads", title: "Downloads", lazy: () => import("./AccountDownloads") }],
    "shop.order.actions": [{ id: "resend", lazy: () => import("./ResendLinks"), permission: MANAGE_ACCESS }],
  },
});
