// hours' web binding (SPEC.md section 8; dev plans/contracts/hours.md): the Hours page, its
// link in the header once somebody has said when the place is open (decision 0056), and Hours
// in the admin's sidebar.
import { defineModule } from "@/kernel";

import { HOURS, MANAGE, PAGE, PATH, api } from "./api";

export default defineModule({
  id: "hours",
  routes: {
    public: [{ path: PATH, lazy: () => import("./pages/Hours") }],
    member: [],
    admin: [{ path: PAGE, lazy: () => import("./pages/AdminHours"), permission: MANAGE }],
  },
  slots: {
    "nav.admin": [{ label: "Hours", to: PAGE, icon: "calendar", permission: MANAGE }],
  },
  links: {
    "nav.public": async () => {
      const { data } = await api.GET(HOURS);
      return data?.set ? [{ label: "Hours", to: PATH }] : [];
    },
  },
});
