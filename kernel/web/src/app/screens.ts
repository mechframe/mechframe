/**
 * The kernel pages' screens, by path, each loaded only when its page opens
 * (`lazyPart`, so a failed load asks again on Try again). A kernel page
 * without one here would show its heading (`Pending`) until its screen is
 * built; every kernel page has one since K4.8.
 */
import type { Lazy } from "../slots/types";

const landing =
  (name: "VerifyEmail" | "SignInByLink" | "ResetPassword" | "AcceptInvite" | "ConfirmEmailChange" | "UndoEmailChange" | "UndoSecondFactor" | "Unsubscribe"): Lazy =>
  () =>
    import("../auth/Landings").then((screens) => ({ default: screens.fromMail(screens[name]) }));

export const SCREENS: Readonly<Record<string, Lazy>> = {
  "/sign-in": () => import("../auth/SignIn"),
  "/sign-up": () => import("../auth/SignUp"),
  "/forgot-password": () => import("../auth/ForgotPassword"),
  "/auth/verify": landing("VerifyEmail"),
  "/auth/link": landing("SignInByLink"),
  "/auth/reset": landing("ResetPassword"),
  "/auth/invite": landing("AcceptInvite"),
  "/auth/email": landing("ConfirmEmailChange"),
  "/auth/email/undo": landing("UndoEmailChange"),
  "/auth/second-factor/undo": landing("UndoSecondFactor"),
  "/notifications/unsubscribe": landing("Unsubscribe"),
  "/account": () => import("../account/Account"),
  "/account/profile": () => import("../account/Profile"),
  "/account/notifications": () => import("../account/Notifications"),
  "/account/activity": () => import("../account/Activity"),
  "/admin": () => import("../admin/Dashboard"),
  "/admin/people": () => import("../admin/People"),
  "/admin/people/invites": () => import("../admin/Invites"),
  "/admin/roles": () => import("../admin/Roles"),
  "/admin/activity": () => import("../admin/Activity"),
  "/admin/moderation": () => import("../admin/Moderation"),
  "/admin/moderation/log": () => import("../admin/ModerationLog"),
  "/admin/trash": () => import("../admin/Trash"),
  "/admin/settings": () => import("../admin/Site"),
  "/admin/settings/features": () => import("../admin/Features"),
  "/admin/settings/system": () => import("../admin/System"),
  "/admin/settings/ai": () => import("../ai/AiSettings"),
  "/admin/settings/sign-in": () => import("../admin/SignInKeys"),
  "/admin/settings/writing": () => import("../ai/Writing"),
  "/admin/settings/writing/styles/:id": () => import("../ai/WritingStyle"),
};
