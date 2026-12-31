// galleries' web binding (SPEC.md section 8; dev plans/contracts/galleries.md): the
// albums at /photos and one at /photos/:slug, which a site's own code may draw
// instead, Photos in the site's header, and Photo albums under Content in the
// admin's sidebar for staff holding `galleries.album.manage`.
import { defineModule } from "@/kernel";

import { MANAGE } from "./api";

export default defineModule({
  id: "galleries",
  routes: {
    public: [
      { path: "/photos", lazy: () => import("./pages/Photos") },
      { path: "/photos/:slug", lazy: () => import("./pages/Album") },
    ],
    member: [],
    admin: [
      { path: "/admin/galleries", lazy: () => import("./pages/AdminGalleries"), permission: MANAGE },
      { path: "/admin/galleries/:id", lazy: () => import("./pages/AdminGallery"), permission: MANAGE },
    ],
  },
  slots: {
    "nav.public": [{ label: "Photos", to: "/photos" }],
    "nav.admin": [{ label: "Photo albums", to: "/admin/galleries", section: "Content", icon: "document", permission: MANAGE }],
  },
});
