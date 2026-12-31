// feeds' web binding (SPEC.md section 8; dev plans/contracts/feeds.md): Feeds, under the
// Dashboard in the admin's sidebar, since it's about every part of the site. The feeds
// themselves are the server's: no page of the app draws one.
import { defineModule } from "@/kernel";

import { MANAGE, PAGE } from "./api";

export default defineModule({
  id: "feeds",
  routes: {
    public: [],
    member: [],
    admin: [{ path: PAGE, lazy: () => import("./pages/AdminFeeds"), permission: MANAGE }],
  },
  slots: {
    "nav.admin": [{ label: "Feeds", to: PAGE, icon: "bell", permission: MANAGE }],
  },
});
