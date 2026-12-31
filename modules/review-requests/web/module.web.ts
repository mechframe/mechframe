// review-requests' web binding (SPEC.md section 8; dev plans/contracts/review-requests.md):
// the page a Stop link opens, Review requests under Content in the sidebar, and the
// "Review requests" section of Settings.
import { defineModule } from "@/kernel";

import { MANAGE, PAGE } from "./api";

export default defineModule({
  id: "review-requests",
  routes: {
    public: [{ path: "/review-requests/stop", lazy: () => import("./pages/StopPage"), whileOff: true }],
    member: [],
    admin: [{ path: PAGE, lazy: () => import("./pages/AdminReviewRequests"), permission: MANAGE }],
  },
  slots: {
    "nav.admin": [{ label: "Review requests", to: PAGE, section: "Content", icon: "chat", permission: MANAGE }],
    "admin.settings.section": [{ id: "review-requests", title: "Review requests", lazy: () => import("./pages/ReviewSettings") }],
  },
});
