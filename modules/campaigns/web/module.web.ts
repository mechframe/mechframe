// campaigns' web binding (SPEC.md section 8; dev plans/contracts/campaigns.md): the
// confirm and unsubscribe pages a newsletter's links open, Newsletter under Content
// in the sidebar with its editor, the "Newsletter" section of Settings, and the news
// box on Create an account.
import { defineModule } from "@/kernel";

import { EMAIL_PERMISSION } from "./api";

export default defineModule({
  id: "campaigns",
  routes: {
    public: [
      { path: "/newsletter/confirm", lazy: () => import("./pages/ConfirmPage") },
      { path: "/newsletter/unsubscribe", lazy: () => import("./pages/UnsubscribePage"), whileOff: true },
    ],
    member: [],
    admin: [
      { path: "/admin/campaigns", lazy: () => import("./pages/AdminNewsletter"), permission: EMAIL_PERMISSION },
      // One route for /admin/campaigns/new and each email's own: a new email's editor
      // stays drawn as its address changes on the first save (CodeRabbit on #134).
      { path: "/admin/campaigns/:id", lazy: () => import("./pages/AdminEmail"), permission: EMAIL_PERMISSION },
    ],
  },
  slots: {
    "nav.admin": [
      { label: "Newsletter", to: "/admin/campaigns", section: "Content", icon: "mail", permission: EMAIL_PERMISSION },
    ],
    "admin.settings.section": [{ id: "campaigns", title: "Newsletter", lazy: () => import("./pages/NewsletterSettings") }],
    "auth.sign_up": [{ id: "news", lazy: () => import("./SignUpNews") }],
  },
});
