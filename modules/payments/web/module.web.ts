// payments' web binding (SPEC.md section 8; dev plans/contracts/marketplace.md §2 A):
// Payments under Marketplace in the sidebar, for the owner alone (it holds
// `payments.settings.manage`), drawn to VM Website's AdminPayments board.
import { defineModule } from "@/kernel";

import { MANAGE } from "./api";

export default defineModule({
  id: "payments",
  routes: {
    public: [],
    member: [],
    admin: [{ path: "/admin/payments", lazy: () => import("./pages/AdminPayments"), permission: MANAGE }],
  },
  slots: {
    "nav.admin": [{ label: "Payments", to: "/admin/payments", section: "Marketplace", icon: "shop", permission: MANAGE }],
  },
});
