// nutrition-facts' web binding (SPEC.md section 8; dev plans/contracts/
// nutrition-facts.md): Nutrition facts under Content in the sidebar for anyone
// who edits panels or puts them live, and a panel's editor. A site's own page
// draws a panel (`public.ts`), so nothing here is public.
import { defineModule } from "@/kernel";

import { EITHER } from "./api";

export default defineModule({
  id: "nutrition-facts",
  routes: {
    public: [],
    member: [],
    admin: [
      { path: "/admin/nutrition-facts", lazy: () => import("./pages/AdminPanels"), permission: EITHER },
      { path: "/admin/nutrition-facts/:id", lazy: () => import("./pages/AdminPanel"), permission: EITHER },
    ],
  },
  slots: {
    "nav.admin": [{ label: "Nutrition facts", to: "/admin/nutrition-facts", section: "Content", icon: "document", permission: EITHER }],
  },
});
