// swap-picker's web binding (SPEC.md section 8; dev plans/contracts/
// swap-picker.md): Swap picker under Content in the sidebar for anyone who
// edits pickers or puts them live, and a place's editor. A site's own page
// draws each picker (`public.ts`), so nothing here is public.
import { defineModule } from "@/kernel";

import { EITHER } from "./api";

export default defineModule({
  id: "swap-picker",
  routes: {
    public: [],
    member: [],
    admin: [
      { path: "/admin/swap-picker", lazy: () => import("./pages/AdminPickers"), permission: EITHER },
      // An editor has an address of its own, so the kit's guard asks before another replaces it.
      { path: "/admin/swap-picker/:place", lazy: () => import("./pages/AdminPicker"), permission: EITHER },
    ],
  },
  slots: {
    "nav.admin": [{ label: "Swap picker", to: "/admin/swap-picker", section: "Content", icon: "document", permission: EITHER }],
  },
});
