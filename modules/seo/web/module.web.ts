// seo's web binding (SPEC.md section 8; dev plans/contracts/seo.md): SEO, under the
// Dashboard in the admin's sidebar, since it's about every part of the site.
import { defineModule } from "@/kernel";

import { READ } from "./api";

export default defineModule({
  id: "seo",
  routes: {
    public: [],
    member: [],
    admin: [{ path: "/admin/seo", lazy: () => import("./pages/AdminSeo"), permission: READ }],
  },
  slots: {
    "nav.admin": [{ label: "SEO", to: "/admin/seo", icon: "search", permission: READ }],
  },
});
