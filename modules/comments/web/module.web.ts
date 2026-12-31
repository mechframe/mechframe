// comments' web binding (SPEC.md section 8; dev plans/contracts/comments.md): the
// comments every public page that draws `CommentParts` gets under its thing
// (`content.comments`, decision 0069), Comments to approve in the admin, and the two
// pages a guest's mail links open.
import { defineModule } from "@/kernel";

const APPROVE = "comments.comment.approve";

export default defineModule({
  id: "comments",
  routes: {
    public: [
      // Full bleed: each draws Confirm's column and its padding itself, as the board does.
      { path: "/comments/confirm", lazy: () => import("./pages/ConfirmPage"), bleed: true },
      { path: "/comments/unsubscribe", lazy: () => import("./pages/UnsubscribePage"), bleed: true, whileOff: true },
    ],
    member: [],
    admin: [{ path: "/admin/comments", lazy: () => import("./pages/AdminComments"), permission: APPROVE }],
  },
  slots: {
    "content.comments": [{ id: "section", lazy: () => import("./Comments") }],
    "nav.admin": [{ label: "Comments to approve", to: "/admin/comments", section: "Community", icon: "people", permission: APPROVE }],
  },
});
