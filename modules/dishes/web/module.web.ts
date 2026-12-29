// dishes' web binding (SPEC.md section 8; dev plans/contracts/dishes.md): Dishes
// under Content in the sidebar for anyone who edits dishes or signs them off,
// and a dish's editor at /admin/dishes/:id. The site's own code draws /dishes
// and /dishes/:slug (`public.ts`), as it draws shop's pages, so nothing here
// is public.
import { defineModule } from "@/kernel";

import { EITHER } from "./api";

export default defineModule({
  id: "dishes",
  routes: {
    public: [],
    member: [],
    admin: [
      { path: "/admin/dishes", lazy: () => import("./pages/DishesAdmin"), permission: EITHER },
      // An editor has an address of its own, so the kit's guard asks before another replaces it.
      { path: "/admin/dishes/:id", lazy: () => import("./pages/DishEditor"), permission: EITHER },
    ],
  },
  slots: {
    "nav.admin": [{ label: "Dishes", to: "/admin/dishes", section: "Content", icon: "document", permission: EITHER }],
  },
});
