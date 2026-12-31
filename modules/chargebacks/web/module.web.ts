// chargebacks' web binding (SPEC.md section 8; dev plans/contracts/chargebacks.md §4):
// Chargebacks under Marketplace in the sidebar, for the owner alone (it holds
// `chargebacks.dispute.manage`), and one opened on an address of its own.
import { defineModule } from "@/kernel";

import { MANAGE, PAGE } from "./api";

export default defineModule({
  id: "chargebacks",
  routes: {
    public: [],
    member: [],
    admin: [
      { path: PAGE, lazy: () => import("./pages/AdminChargebacks"), permission: MANAGE },
      { path: `${PAGE}/:id`, lazy: () => import("./pages/AdminChargeback"), permission: MANAGE },
    ],
  },
  slots: {
    "nav.admin": [{ label: "Chargebacks", to: PAGE, section: "Marketplace", icon: "shop", permission: MANAGE }],
  },
});
